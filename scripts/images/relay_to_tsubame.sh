#!/bin/bash
# Move task images from the Docker build host (prg) to TSUBAME through this machine and
# convert them to SIF inside a compute job (TSUBAME login nodes cannot run mksquashfs and
# prg has no route to TSUBAME).
#   relay_to_tsubame.sh [image ...]      default: every yuka-task-* image on prg
set -euo pipefail
BUILD_HOST=${BUILD_HOST:-prg}; HPC=${HPC:-tsubame}; HPC_TARS=${HPC_TARS:-'~/yuka-gs/tars'}
STAGE=${STAGE:-$(mktemp -d)}
if [ $# -eq 0 ]; then
  mapfile -t IMAGES < <(ssh -o BatchMode=yes "$BUILD_HOST" 'docker images --format "{{.Repository}}:{{.Tag}}" | grep "^yuka-task-"')
else
  IMAGES=("$@")
fi
ssh -o BatchMode=yes "$HPC" "mkdir -p $HPC_TARS"
for img in "${IMAGES[@]}"; do
  name=${img%%:*}
  echo "== $img"
  ssh -o BatchMode=yes "$BUILD_HOST" "docker save $img | gzip -1 > /tmp/$name.tar.gz"
  scp -q "$BUILD_HOST:/tmp/$name.tar.gz" "$STAGE/"
  scp -q "$STAGE/$name.tar.gz" "$HPC:$HPC_TARS/"
  ssh -o BatchMode=yes "$HPC" "cd $HPC_TARS && gunzip -f $name.tar.gz"
  rm -f "$STAGE/$name.tar.gz"
done
echo "tarballs in $HPC:$HPC_TARS; now: ssh $HPC 'cd ~/yuka && qsub -g tga-aca-bench scripts/tsubame/job_build_sifs.sh'"
