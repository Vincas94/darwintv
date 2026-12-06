# dtv-init: the first process of a DarwinTV kernel (init.c).
#
#   make -C tools/init               builds dtv-init, a freestanding arm64 Mach-O executable
#   make -C tools/init clean
#
# Needs Xcode's clang and ld only.  The executable is built for the iOS platform, the one the
# kernel is built for (scripts/build-xnu.sh: PLATFORM=iPhoneOS), and for no minimum OS lower
# than the SDK: it calls the kernel, nothing else.  -Wl,-adhoc_codesign: the linker signs it
# ad hoc (it does not by itself for a static executable without libSystem).

SDKVERSION ?= $(shell xcrun -sdk iphoneos -show-sdk-version)
SDKROOT ?= $(shell xcrun -sdk iphoneos -show-sdk-path)
CC ?= xcrun clang

CFLAGS = -target arm64-apple-ios$(SDKVERSION) -isysroot $(SDKROOT) -O2 -Wall -Wextra -Werror \
	-ffreestanding -fno-builtin -fno-stack-protector -fno-common
LDFLAGS = -nostdlib -static -Wl,-adhoc_codesign -Wl,-e,_start -Wl,-map,dtv-init.map

dtv-init: init.c
	$(CC) $(CFLAGS) $(LDFLAGS) -o $@ $<

clean:
	rm -f dtv-init dtv-init.map

.PHONY: clean
