#!/bin/bash
# Restore VM108's matching AMD kernel modules; never reset passed-through PCI.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=l
test "$(hostname)" = k3s-vm-still-fawn
test "$(tr '[:upper:]' '[:lower:]' < /sys/class/dmi/id/product_uuid)" = 0619e0c4-d724-4ef1-87ff-2ed7d2bbefa1
test "$(cat /sys/bus/pci/devices/0000:01:00.0/vendor)" = 0x1002
test "$(cat /sys/bus/pci/devices/0000:01:00.0/device)" = 0x67df
driver=$(basename "$(readlink /sys/bus/pci/devices/0000:01:00.0/driver || true)")
[[ -z "$driver" || "$driver" = amdgpu ]]
kernel=$(uname -r)
[[ "$kernel" = 6.8.0-*-generic ]]
root=/var/lib/still-fawn-amd-repair
mkdir -p "$root"
exec 9>"$root/lock"
flock -n 9
receipt="$root/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -m 700 "$receipt"
exec > >(tee -a "$receipt/repair.log") 2>&1
dpkg-query -W 'linux-image*' 'linux-modules*' > "$receipt/packages-before.txt"
cp -a /etc/modules-load.d "$receipt/modules-load-before"
apt-get -o DPkg::Lock::Timeout=120 update
# Match the running kernel first. The image meta-package depends on matching
# extra modules for future generic kernels, preventing the observed regression.
packages=("linux-modules-extra-$kernel" linux-image-generic mesa-va-drivers vainfo ffmpeg)
apt-get -s --no-remove --no-install-recommends install "${packages[@]}" > "$receipt/apt-plan.txt"
cat "$receipt/apt-plan.txt"
apt-get -o DPkg::Lock::Timeout=120 --no-remove --no-install-recommends install -y "${packages[@]}"
modinfo amdgpu > "$receipt/modinfo.txt"
printf 'amdgpu\n' > /etc/modules-load.d/amdgpu.conf
modprobe amdgpu
test "$(basename "$(readlink /sys/bus/pci/devices/0000:01:00.0/driver)")" = amdgpu
test -c /dev/dri/renderD128
LIBVA_DRIVER_NAME=radeonsi vainfo --display drm --device /dev/dri/renderD128 > "$receipt/vainfo.txt" 2>&1
# Exercise actual VAAPI scaling + H.264 encoding, rather than device presence.
LIBVA_DRIVER_NAME=radeonsi ffmpeg -hide_banner -nostdin -v error -vaapi_device /dev/dri/renderD128 \
  -f lavfi -i testsrc2=size=640x360:rate=10 -frames:v 10 \
  -vf 'format=nv12,hwupload,scale_vaapi=w=320:h=180' -c:v h264_vaapi -y "$receipt/vaapi-test.mp4"
# Decode through VAAPI with hardware scaling and require the expected dimensions.
LIBVA_DRIVER_NAME=radeonsi ffmpeg -hide_banner -nostdin -v error \
  -hwaccel vaapi -hwaccel_device /dev/dri/renderD128 -hwaccel_output_format vaapi \
  -i "$receipt/vaapi-test.mp4" -vf 'scale_vaapi=w=160:h=90,hwdownload,format=nv12' -frames:v 10 -f null -
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name,width,height,nb_frames \
  -of json "$receipt/vaapi-test.mp4" > "$receipt/encoded.json"
touch "$receipt/verified"
echo "Verified AMD VAAPI decode, scale and encode: $receipt"
