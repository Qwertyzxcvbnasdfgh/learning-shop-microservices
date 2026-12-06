"""Trusted broker: only tagged builds, exports and fixed Minikube image import."""
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
import socket
import tarfile
import tempfile
from urllib.parse import parse_qs, urlsplit

import docker

from policy import allowed


class UnixConnection(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(900)
        self.sock.connect('/var/run/docker.sock')


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'

    def do_HEAD(self):
        self.handle_request()

    def do_GET(self):
        self.handle_request()

    def do_POST(self):
        self.handle_request()

    def do_DELETE(self):
        self.send_error(403)

    def handle_request(self):
        if not allowed(self.command, self.path):
            self.send_error(403, 'Docker capability not granted')
            return
        if urlsplit(self.path).path == '/learning-shop/load':
            try:
                tag = parse_qs(urlsplit(self.path).query)['tag'][0]
                client = docker.from_env()
                node = client.containers.get('learning-shop-minikube')
                # This command is constant; caller cannot choose node, path, user or argv.
                with tempfile.TemporaryFile() as image:
                    for chunk in client.images.get(tag).save(named=True):
                        image.write(chunk)
                    image.seek(0)
                    with tempfile.TemporaryFile() as archive:
                        with tarfile.open(fileobj=archive, mode='w') as t:
                            info = tarfile.TarInfo('learning-shop-ci-image.tar')
                            image.seek(0, 2)
                            info.size = image.tell()
                            image.seek(0)
                            t.addfile(info, image)
                        archive.seek(0)
                        node.put_archive('/var/lib/minikube', archive.read())
                result = node.exec_run(['ctr', '-n', 'k8s.io', 'images', 'import', '/var/lib/minikube/learning-shop-ci-image.tar'])
                if result.exit_code:
                    self.log_error('Fixed image import failed: %s', result.output.decode(errors='replace')[-800:])
                    raise RuntimeError('Image import failed')
                data = json.dumps({'loaded': tag}).encode()
                self.send_response(200)
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except Exception as exc:
                self.send_error(502, type(exc).__name__)
            return
        upstream = UnixConnection('docker')
        try:
            # Docker legacy builder sends a finite tar context, not arbitrary daemon calls.
            length = int(self.headers.get('Content-Length', '0'))
            if length > 50*1024*1024:
                self.send_error(413)
                return
            buffered = None
            if self.headers.get('Transfer-Encoding'):
                if self.headers['Transfer-Encoding'].lower() != 'chunked':
                    self.send_error(400)
                    return
                buffered = tempfile.TemporaryFile()
                while True:
                    size = int(self.rfile.readline().split(b';')[0], 16)
                    if not size:
                        while self.rfile.readline() not in (b'\r\n', b''):
                            pass
                        break
                    length += size
                    if length > 50*1024*1024:
                        self.send_error(413)
                        buffered.close()
                        return
                    remaining_chunk = size
                    while remaining_chunk:
                        data = self.rfile.read(min(remaining_chunk, 65536))
                        if not data:
                            raise ConnectionError('Truncated chunk')
                        buffered.write(data)
                        remaining_chunk -= len(data)
                    if self.rfile.read(2) != b'\r\n':
                        raise ValueError('Invalid chunk')
                buffered.seek(0)
            upstream.putrequest(self.command, self.path)
            for name in ('Content-Type', 'User-Agent'):
                if self.headers.get(name):
                    upstream.putheader(name, self.headers[name])
            upstream.putheader('Content-Length', str(length))
            upstream.endheaders()
            remaining = length
            while remaining:
                chunk = (buffered or self.rfile).read(min(1024*1024, remaining))
                if not chunk:
                    raise ConnectionError('Truncated context')
                upstream.send(chunk)
                remaining -= len(chunk)
            response = upstream.getresponse()
            self.send_response(response.status)
            self.send_header('Content-Type', response.getheader('Content-Type', 'application/json'))
            for name in ('API-Version', 'Docker-Experimental', 'Builder-Version', 'OSType'):
                if response.getheader(name):
                    self.send_header(name, response.getheader(name))
            self.end_headers()
            if self.command != 'HEAD':
                while chunk := response.read(65536):
                    self.wfile.write(chunk)
                    self.wfile.flush()
        finally:
            upstream.close()
            if 'buffered' in locals() and buffered:
                buffered.close()


if __name__ == '__main__':
    ThreadingHTTPServer(('0.0.0.0', 2375), Handler).serve_forever()
