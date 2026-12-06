"""Durable outbox relay (payments) and idempotent consumer (orders)."""
import json
import logging
import os
import signal
from pathlib import Path
import time

import pika
from sqlalchemy import select

from shop.app import apply_event, create_app
from shop.models import Outbox

log = logging.getLogger('worker')


def connect():
    parameters = pika.URLParameters(os.environ['AMQP_URL'])
    parameters.socket_timeout = 3
    parameters.blocked_connection_timeout = 5
    parameters.heartbeat = 30
    connection = pika.BlockingConnection(parameters)
    channel = connection.channel()
    channel.queue_declare(queue='orders.dead', durable=True)
    channel.queue_declare(queue='orders.payments', durable=True,
                          arguments={'x-dead-letter-exchange': '', 'x-dead-letter-routing-key': 'orders.dead'})
    return connection, channel


def main():
    # Exit through finally so channels close and unacked messages are requeued.
    def shutdown(signum, frame):
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    app = create_app()
    role = os.environ['SERVICE']
    if role not in ('orders', 'payments'):
        raise RuntimeError('Worker role must be orders or payments')
    Path('/tmp/worker-heartbeat').unlink(missing_ok=True)
    # Bounded reconnect budget; Docker restarts failed workers with a bounded policy.
    for attempt in range(5):
        connection = None
        try:
            connection, channel = connect()
            def heartbeat():
                Path('/tmp/worker-heartbeat').touch()
                connection.call_later(10, heartbeat)
            heartbeat()
            if role == 'payments':
                channel.confirm_delivery()
                while True:
                    with app.state.sessions() as s:
                        rows = s.scalars(select(Outbox).where(Outbox.sent.is_(False)).limit(20)
                                         .with_for_update(skip_locked=True)).all()
                        for event in rows:
                            channel.basic_publish(exchange='', routing_key='orders.payments',
                                                  body=json.dumps(event.payload), mandatory=True,
                                                  properties=pika.BasicProperties(delivery_mode=2, content_type='application/json'))
                            event.sent = True
                        s.commit()
                    connection.sleep(1)
            else:
                channel.basic_qos(prefetch_count=1)

                def consume(ch, method, properties, body):
                    try:
                        with app.state.sessions() as s:
                            apply_event(s, json.loads(body))
                    except (ValueError, KeyError, TypeError):
                        log.error(json.dumps({'event': 'invalid_event', 'action': 'dead_letter'}))
                        ch.basic_nack(method.delivery_tag, requeue=False)
                        return
                    # Database errors escape; no ack, broker redelivers on disconnect.
                    ch.basic_ack(method.delivery_tag)

                channel.basic_consume(queue='orders.payments', on_message_callback=consume)
                channel.start_consuming()
        except Exception as exc:
            Path('/tmp/worker-heartbeat').unlink(missing_ok=True)
            log.error(json.dumps({'event': 'worker_failure', 'attempt': attempt + 1, 'error_type': type(exc).__name__}))
            time.sleep(min(2 ** attempt, 8))
        finally:
            if connection and connection.is_open:
                connection.close()
    raise SystemExit('Worker retry budget exhausted')


if __name__ == '__main__':
    main()
