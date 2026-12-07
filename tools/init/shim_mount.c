/*
 * dtv-shim-mount: mount on a root of tvOS, answering launchd (Q70).
 *
 * On a root that is a block device, launchd runs /sbin/mount -P 1 as pid 3,
 * and a non-zero exit panics the kernel.  What -P mounts on the volumes of
 * Apple's, a root of ours has none: the disk of DarwinTV is a disk of ours.
 * So -P is answered 0, and it is printed.
 *
 * Every other call goes to Apple's mount, renamed /sbin/mount.real, with the
 * same arguments and environment: the rest of the boot is answered as Apple
 * wrote it.
 *
 * It is installed as /sbin/mount on the root by scripts/tvosroot-mount-shim.sh.
 * tvOS 16.6 has no shell: /bin holds df and ps alone, so the answer is a
 * program, not a script.
 *
 * The idea is that of the OnePlus Pad 2 Pro port of macOS
 * (yzddmr6/onepluspad-2pro-macos, image/system-template.sh,
 * BSD-2-Clause-Patent): a script that answers 0 to -P and calls the real mount
 * otherwise.  Read and rewritten here; nothing of it is copied.
 */

#include "dtv.h"

static void
print_arguments(int argc, char **argv)
{
	int i;

	dtv_printf(" %d argument%s:", argc - 1, argc == 1 ? "" : "s");
	for (i = 1; i < argc; i++) {
		dtv_printf(" %s", argv[i]);
	}
	dtv_printf("\n");
}

int
main(int argc, char **argv, char **envp)
{
	if (argc > 1 && strcmp(argv[1], "-P") == 0) {
		dtv_printf("dtv shim: mount -P answers 0;");
		print_arguments(argc, argv);
		return 0;
	}
	dtv_printf("dtv shim: mount goes to /sbin/mount.real;");
	print_arguments(argc, argv);
	scall(SYS_EXECVE, (long)"/sbin/mount.real", (long)argv, (long)envp, 0, 0, 0);
	dtv_printf("dtv shim: execve of /sbin/mount.real failed, errno %ld\n", dtv_err);
	dtv_exit(127);
}
