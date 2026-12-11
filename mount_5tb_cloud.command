#!/bin/zsh
# Re-mounts gdrive5tb:JiNXd_Studio_5TB into SINGULARITY_ENGINE_RD/cloud_drive_5tb (2GB VFS cache cap)
MOUNT_PT="$HOME/Desktop/SINGULARITY_ENGINE_RD/cloud_drive_5tb"
mkdir -p "$MOUNT_PT"

if df -h "$MOUNT_PT" | grep -q "5.0Ti"; then
  echo "✓ 5TB Cloud Drive is already mounted at $MOUNT_PT"
  exit 0
fi

/opt/homebrew/bin/rclone nfsmount gdrive5tb:JiNXd_Studio_5TB "$MOUNT_PT" \
  --vfs-cache-mode writes \
  --vfs-cache-max-size 2G \
  --vfs-cache-max-age 1h \
  --dir-cache-time 30s \
  --daemon

sleep 2
df -h "$MOUNT_PT"
echo "✓ 5TB Cloud Drive mounted cleanly."
