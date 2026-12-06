"""Deliberately small Docker capability boundary. No generic container/exec API."""
import re
from urllib.parse import parse_qs, unquote, urlsplit

TAG = re.compile(r'^learning-shop-ci:[a-zA-Z0-9_.-]{1,80}$')


def allowed(method, target):
    url = urlsplit(target)
    path = re.sub(r'^/v\d+\.\d+', '', url.path)
    query = parse_qs(url.query)
    if '%' in url.path or '..' in path or url.fragment:
        return False
    if method in ('GET', 'HEAD') and path in ('/_ping', '/version'):
        return not query
    if method == 'POST' and path == '/build':
        # No remote contexts, arbitrary networking, mounts, entitlements or build args.
        if set(query) - {'t', 'dockerfile', 'version', 'rm', 'forcerm', 'networkmode'}:
            return False
        return (len(query.get('t', [])) == 1 and bool(TAG.fullmatch(query['t'][0]))
                and query.get('dockerfile', ['Dockerfile']) == ['Dockerfile']
                and query.get('networkmode', ['default']) == ['default'])
    if method == 'POST' and path == '/learning-shop/load':
        return set(query) == {'tag'} and len(query['tag']) == 1 and bool(TAG.fullmatch(query['tag'][0]))
    if method == 'GET' and path != '/images/get' and path.startswith('/images/') and path.endswith('/get'):
        return not query and bool(TAG.fullmatch(path[len('/images/'):-len('/get')]))
    if method == 'GET' and path == '/images/get':
        return set(query) == {'names'} and all(TAG.fullmatch(tag) for tag in query['names'])
    return False
