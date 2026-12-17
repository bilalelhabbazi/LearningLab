import os

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


class Storage:
    def __init__(self):
        self.bucket = os.getenv('S3_BUCKET', 'learning-private')
        options = dict(aws_access_key_id=os.environ['S3_ACCESS_KEY'], aws_secret_access_key=os.environ['S3_SECRET_KEY'], region_name='us-east-1', config=Config(signature_version='s3v4', s3={'addressing_style': 'path'}, connect_timeout=5, read_timeout=30))
        self.internal = boto3.client('s3', endpoint_url=os.environ['S3_ENDPOINT'], **options)
        self.public = boto3.client('s3', endpoint_url=os.environ['S3_PUBLIC_ENDPOINT'], **options)

    def upload(self, file, key, content_type):
        try:
            self.internal.head_bucket(Bucket=self.bucket)
        except ClientError as error:
            if error.response['Error']['Code'] not in ('404', 'NoSuchBucket'):
                raise
            try:
                self.internal.create_bucket(Bucket=self.bucket)
            except ClientError as create_error:
                if create_error.response['Error']['Code'] != 'BucketAlreadyOwnedByYou':
                    raise
        self.internal.upload_fileobj(file, self.bucket, key, ExtraArgs={'ContentType': content_type})

    def open(self, key):
        return self.internal.get_object(Bucket=self.bucket, Key=key)['Body']

    def access_url(self, key):
        return self.public.generate_presigned_url('get_object', Params={'Bucket': self.bucket, 'Key': key}, ExpiresIn=300)


def get_storage():
    return DiskStorage() if os.getenv("LAB_MEDIA") else Storage()

# Stockage du lanceur local uniquement. Les URL expirent après cinq minutes.
import hashlib
import hmac
import secrets
import shutil
import time
from pathlib import Path

class DiskStorage:
    secret = secrets.token_bytes(32)

    def __init__(self):
        self.directory = Path(os.environ["LAB_MEDIA"])

    @staticmethod
    def name(key):
        return hashlib.sha256(key.encode()).hexdigest()

    def upload(self, file, key, content_type):
        with (self.directory / self.name(key)).open("xb") as target:
            shutil.copyfileobj(file, target)

    def open(self, key):
        return (self.directory / self.name(key)).open("rb")

    def sign(self, name, until):
        return hmac.digest(self.secret, f"{name}:{until}".encode(), "sha256").hex()

    def access_url(self, key):
        name, until = self.name(key), int(time.time()) + 300
        return f"/media/{name}?until={until}&signature={self.sign(name, until)}"
