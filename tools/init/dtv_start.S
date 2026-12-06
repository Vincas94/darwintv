/*
 * dtv_start.S: the entry point of the programs of tools/init, those built from
 * dtv.c.  C names take one underscore on Darwin, so this is _start, the symbol
 * the linker is told to start with (LC_UNIXTHREAD).
 *
 * exec_mach_imgact_copyout_strings() (bsd/kern/kern_exec.c) leaves the arguments
 * on the stack the process starts with, and sp at the count:
 *
 *     argc | argv[0] .. argv[argc-1] | NULL | envp[0] .. | NULL | exec_path ..
 *
 * each slot eight bytes, argc included ("argc (int32, stored in a ptr_size
 * area)", says the function).
 */

	.text
	.align	2
	.globl	_start
_start:
	ldr	x0, [sp]		/* x0: argc, the count of arguments */
	add	x1, sp, #8		/* x1: argv, the array after the slot of argc */
	add	x2, x1, x0, lsl #3	/* x2: envp, the array after argv */
	add	x2, x2, #8		/*    ... and the NULL that ends argv */
	bl	_main			/* x0: what main() returns */
	bl	_dtv_exit		/* x0 goes to exit(2) as is */
