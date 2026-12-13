import argparse
import base64
import re
import secrets
import struct
import time
import zlib
from urllib.parse import urljoin

import requests


def png_image():
    def chunk(name, content):
        checksum = zlib.crc32(name + content) & 0xffffffff
        return struct.pack('!I', len(content)) + name + content + struct.pack('!I', checksum)

    header = chunk(b'IHDR', struct.pack('!IIBBBBB', 1, 1, 8, 2, 0, 0, 0))
    pixels = chunk(b'IDAT', zlib.compress(b'\x00\xff\xff\xff'))
    image = b'\x89PNG\r\n\x1a\n' + header + pixels + chunk(b'IEND', b'')
    return 'data:image/png;base64,' + base64.b64encode(image).decode()


def expect(response, status):
    if response.status_code != status:
        raise RuntimeError(f'{response.request.method} {response.url}: expected {status}, got {response.status_code}')
    return response


def check_site(base, functional):
    with requests.Session() as session:
        def request(method, path, **kwargs):
            return session.request(method, urljoin(base + '/', path), timeout=(10, 30), **kwargs)

        response = expect(request('GET', '/'), 200)
        if 'Kittygram' not in response.text:
            raise RuntimeError('The main page is not Kittygram.')
        if re.search(r'nginx/\d', response.headers.get('Server', ''), re.I):
            raise RuntimeError('Public Nginx still exposes its version; check the outer server too.')
        scripts = re.findall(r'<script[^>]+src=["\']([^"\']+)', response.text)
        if not scripts:
            raise RuntimeError('No JavaScript bundle found on the main page.')
        bundle = expect(request('GET', scripts[0]), 200)
        if 'javascript' not in bundle.headers.get('Content-Type', ''):
            raise RuntimeError('The JavaScript URL does not return JavaScript.')
        expect(request('GET', '/admin/login/'), 200)
        css = expect(request('GET', '/static/admin/css/base.css'), 200)
        if 'text/css' not in css.headers.get('Content-Type', ''):
            raise RuntimeError('Admin static files do not return CSS.')
        expect(request('GET', '/api/cats/'), 401)
        print('Frontend, JavaScript, admin CSS, API routing and Server header: OK.')
        if not functional:
            return

        username = 'deploy_' + secrets.token_hex(8)
        password = secrets.token_urlsafe(32)
        cat_id = None
        registered = False
        token = None
        try:
            expect(request('POST', '/api/users/', json={
                'username': username, 'password': password,
            }), 201)
            registered = True
            response = expect(request('POST', '/api/token/login/', json={
                'username': username, 'password': password,
            }), 200)
            token = response.json()['auth_token']
            session.headers['Authorization'] = f'Token {token}'
            response = expect(request('POST', '/api/cats/', json={
                'name': 'Deploy check', 'color': '#FFFFFF', 'birth_year': 2020,
                'image': png_image(),
            }), 201)
            cat_id = response.json()['id']
            photo = response.json().get('image')
            if not photo:
                raise RuntimeError('The created cat has no photo URL.')
            image = expect(request('GET', photo), 200)
            if not image.headers.get('Content-Type', '').startswith('image/'):
                raise RuntimeError('The uploaded photo URL does not return an image.')
            response = expect(request('PATCH', f'/api/cats/{cat_id}/', json={
                'name': 'Edited check',
            }), 200)
            if response.json()['name'] != 'Edited check':
                raise RuntimeError('The cat name was not updated.')
            expect(request('GET', f'/api/cats/{cat_id}/'), 200)
            expect(request('DELETE', f'/api/cats/{cat_id}/'), 204)
            cat_id = None
            print('Registration, login, create/edit cat and uploaded photo: OK.')
        finally:
            if cat_id is not None and token:
                expect(request('DELETE', f'/api/cats/{cat_id}/'), 204)
            if registered:
                if not token:
                    response = expect(request('POST', '/api/token/login/', json={
                        'username': username, 'password': password,
                    }), 200)
                    session.headers['Authorization'] = f"Token {response.json()['auth_token']}"
                expect(request('DELETE', '/api/users/me/', json={
                    'current_password': password,
                }), 204)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('url')
    parser.add_argument('--functional', action='store_true')
    parser.add_argument('--wait', type=int, default=120)
    args = parser.parse_args()
    base = args.url.rstrip('/')
    deadline = time.monotonic() + args.wait
    while True:
        try:
            response = requests.get(base + '/', timeout=(5, 10))
            if response.status_code == 200:
                break
        except requests.RequestException:
            pass
        if time.monotonic() >= deadline:
            raise SystemExit('The site did not become ready before the timeout.')
        time.sleep(5)
    check_site(base, args.functional)


if __name__ == '__main__':
    main()
