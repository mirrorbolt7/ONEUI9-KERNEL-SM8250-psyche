# AnyKernel3 Ramdisk Mod Script — Xiaomi 12X (psyche) One UI 9 Kernel
# Boot Header v3 safe: flashes ONLY kernel Image into boot partition.
# Intentionally NEVER modifies vendor_boot (stock recovery + vendor ramdisk + dtb)
# or dtbo (preserves stock lockscreen brightness / panel calibration).

## AnyKernel setup
# begin properties
properties() { '
kernel.string=Xiaomi 12X (psyche) One UI 9 Kernel
do.devicecheck=1
do.modules=0
do.systemless=1
do.cleanup=1
do.cleanuponabort=0
device.name1=psyche
device.name2=psyche_global
device.name3=psyche_in
supported.versions=
supported.patchlevels=
'; } # end properties

# shell variables
block=boot;
is_slot_device=auto;
ramdisk_compression=auto;
patch_vbmeta_flag=auto;
no_block_display=1;

## AnyKernel methods (DO NOT CHANGE)
. tools/ak3-core.sh;

if [ -f "$home/build.info" ]; then
  while IFS= read -r line; do
    ui_print "  $line";
  done < "$home/build.info";
fi

if [ ! -f "$home/Image" ]; then
  abort "Kernel Image missing from AnyKernel3 package!";
fi

ui_print "  -> Target: boot Image only (stock vendor & recovery partitions untouched)";

## AnyKernel boot install (Image only)
split_boot;

flash_boot;
## end boot install
