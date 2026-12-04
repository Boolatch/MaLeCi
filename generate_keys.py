import argparse
import os
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization as s
ROOT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('users',nargs='+'); args=parser.parse_args()
    for user in args.users:
        if not user.isascii() or not user.isalnum(): parser.error('Use alphanumeric user IDs')
        private=ROOT/'keys/private'/f'{user}.pem'; public=ROOT/'keys/public'/f'{user}.pem'
        if private.exists() or public.exists(): raise SystemExit(f'Credentials already exist for {user}; refusing overwrite')
        private.parent.mkdir(parents=True,exist_ok=True); public.parent.mkdir(parents=True,exist_ok=True)
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        with os.fdopen(os.open(private,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:
            f.write(key.private_bytes(s.Encoding.PEM,s.PrivateFormat.PKCS8,s.NoEncryption()))
        with public.open('xb') as f: f.write(key.public_key().public_bytes(s.Encoding.PEM,s.PublicFormat.SubjectPublicKeyInfo))
        print(f'Provisioned {user}')
if __name__=='__main__': main()
