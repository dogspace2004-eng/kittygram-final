import os
import secrets
from pathlib import Path
from urllib.parse import urlsplit


def read_values(text):
    values = {}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith('#') and '=' in line:
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip()
    return values


def main():
    source = os.environ.get('APP_ENV', '')
    if not source.strip():
        raise SystemExit('GitHub Secret ENV_FILE is empty; existing .env preserved.')
    target = Path('.env')
    existing = read_values(target.read_text()) if target.exists() else {}
    values = read_values(source)
    for key in ('POSTGRES_DB', 'POSTGRES_USER', 'POSTGRES_PASSWORD'):
        if not values.get(key, '').strip("'\""):
            raise SystemExit(f'ENV_FILE must contain a nonempty {key}.')
    public_url = os.environ['PUBLIC_URL'].rstrip('/')
    url = urlsplit(public_url)
    if url.scheme not in ('http', 'https') or not url.hostname:
        raise SystemExit('PUBLIC_URL must be an HTTP(S) URL.')
    if not values.get('DB_HOST', '').strip("'\""):
        values['DB_HOST'] = 'postgres'
    if not values.get('DB_PORT', '').strip("'\""):
        values['DB_PORT'] = '5432'
    if not values.get('SECRET_KEY', '').strip("'\""):
        previous = existing.get('SECRET_KEY', '')
        values['SECRET_KEY'] = previous if previous.strip("'\"") else secrets.token_hex(32)
    values['DEBUG'] = 'False'
    if not values.get('ALLOWED_HOSTS', '').strip("'\""):
        values['ALLOWED_HOSTS'] = ','.join((url.hostname, 'localhost', '127.0.0.1', 'backend'))
    if not values.get('CSRF_TRUSTED_ORIGINS', '').strip("'\""):
        values['CSRF_TRUSTED_ORIGINS'] = public_url
    values['DOCKERHUB_USERNAME'] = os.environ['DOCKERHUB_USERNAME']
    temporary = Path('.env.deploy-tmp')
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        stream.write(''.join(f'{key}={value}\n' for key, value in values.items()))
    temporary.chmod(0o600)
    temporary.replace(target)
    print('Deployment environment prepared; secret values are not printed.')


if __name__ == '__main__':
    main()
