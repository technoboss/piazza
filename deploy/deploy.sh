#!/usr/bin/env bash

set -euo pipefail

IMAGE="mcurtisdon/piazza:${IMAGE_TAG:?IMAGE_TAG is not set}"

echo "Pulling ${IMAGE}"
docker pull "${IMAGE}"

echo "Replacing the running container"
docker rm -f piazza 2>/dev/null || true   

docker run -d \
  --name piazza \
  --restart unless-stopped \
  --env-file /opt/piazza/piazza.env \
  -v /opt/piazza/data:/data \
  -p 80:8000 \
  "${IMAGE}"

# Remove old, unused images so the disk does not fill up over time.
docker image prune -f

echo "Deployed ${IMAGE}"
# the fingerprint of the exact image now running is display.
docker image inspect --format 'Digest: {{index .RepoDigests 0}}' "${IMAGE}"
