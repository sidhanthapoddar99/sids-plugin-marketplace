#!/bin/sh
# Idempotent. Creates the apps' bucket, S3_BUCKET, when it is missing. Run by the seaweedfs-init one-shot
# (`ctl db migrate`), inside the seaweedfs image, after the store reports it accepts writes.
set -eu
: "${S3_BUCKET:?}" "${S3_ACCESS_KEY:?}" "${S3_SECRET_KEY:?}"
case "$S3_BUCKET" in
  *[!a-z0-9.-]*|?|??|[.-]*|*[.-]) echo "S3_BUCKET '$S3_BUCKET' is not a bucket name: 3 to 63 lower-case letters, digits, dots and dashes" >&2; exit 1 ;;
esac
[ "${#S3_BUCKET}" -le 63 ] || { echo "S3_BUCKET is longer than 63 characters" >&2; exit 1; }
bucket="http://seaweedfs:8333/$S3_BUCKET"
sign="aws:amz:${S3_REGION:-us-east-1}:s3"
status=$(curl --silent --max-time 10 --output /dev/null --write-out '%{http_code}' \
  --aws-sigv4 "$sign" --user "$S3_ACCESS_KEY:$S3_SECRET_KEY" --head "$bucket")
case "$status" in
  200) echo "bucket $S3_BUCKET exists" ;;
  404) curl --fail --silent --show-error --max-time 10 --output /dev/null \
         --aws-sigv4 "$sign" --user "$S3_ACCESS_KEY:$S3_SECRET_KEY" -X PUT "$bucket"
       echo "bucket $S3_BUCKET created" ;;
  *)   echo "checking bucket $S3_BUCKET failed: HTTP $status (403 is a wrong S3_ACCESS_KEY or S3_SECRET_KEY)" >&2; exit 1 ;;
esac
