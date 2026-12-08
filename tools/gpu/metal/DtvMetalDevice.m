/*
 * DtvMetalDevice.m — DarwinTV Metal discovery stub device bundle for tvOS 16.6 (ADR 0013, step 1).
 *
 * Ported and adapted from oosexgang/hakios-xnu-kernel at e72c3ed:
 *   - components/metal/src/metal_driver.m
 *   - components/metal/src/metal_stubdev.m
 *
 * Copyright © 2026 HakiOS contributors; modifications © 2026 DarwinTV contributors
 * SPDX-License-Identifier: APSL-2.0
 */

#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <mach/mach.h>
#import <objc/runtime.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <sys/sysctl.h>

#if defined(__has_include) && __has_include(<IOKit/IOKitLib.h>)
#include <IOKit/IOKitLib.h>
#else
/*
 * AppleTVOS SDK omits IOKit.framework headers even though IOKit.framework is
 * present in the tvOS dyld shared cache. Declare the exact C ABI prototypes.
 */
typedef mach_port_t io_object_t;
typedef io_object_t io_service_t;

#define IO_OBJECT_NULL ((io_object_t)0)

extern kern_return_t IOObjectRetain(io_object_t object);
extern kern_return_t IOObjectRelease(io_object_t object);
#endif

/*
 * Private base class in Metal.framework. Only the class name and -init are
 * declared; none of Apple's ivars are named, leaving layout to the non-fragile
 * Objective-C runtime.
 */
@interface _MTLDevice : NSObject
- (instancetype)init;
@end

@interface DtvMetalDevice : _MTLDevice {
	io_service_t _acceleratorService;
}
- (instancetype)initWithAcceleratorPort:(io_service_t)port;
@end

static _Atomic unsigned long g_dtv_log_count = 0;

static void dtv_log_msg(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

static void dtv_log_msg(const char *fmt, ...)
{
	const char *prog = getprogname();
	char msg[512];
	va_list ap;

	va_start(ap, fmt);
	vsnprintf(msg, sizeof(msg), fmt, ap);
	va_end(ap);

	fprintf(stderr, "dtvmetal[%s %d]: %s\n", prog != NULL ? prog : "?", (int)getpid(), msg);
	fflush(stderr);
}

/*
 * Log one line per device call: the first 200 lines of a process, then one in 100.
 */
static void dtv_log_selector(SEL cmd)
{
	unsigned long n = atomic_fetch_add_explicit(&g_dtv_log_count, 1, memory_order_relaxed);

	if (n < 200 || (n % 100) == 0) {
		const char *prog = getprogname();
		fprintf(stderr, "dtvmetal[%s %d]: %s\n", prog != NULL ? prog : "?", (int)getpid(),
			cmd != NULL ? sel_getName(cmd) : "?");
		fflush(stderr);
	}
}

/*
 * Return-type-matched logging stubs, adapted from HakiOS metal_stubdev.m.
 * Exact sizes above 16 bytes avoid writing past a caller's indirect-result
 * buffer on AAPCS64.
 */
struct dtv_ret16 {
	unsigned long v[2];
};
struct dtv_ret24 {
	unsigned long v[3];
};
struct dtv_ret32 {
	unsigned long v[4];
};
struct dtv_ret40 {
	unsigned long v[5];
};
struct dtv_ret48 {
	unsigned long v[6];
};
struct dtv_ret56 {
	unsigned long v[7];
};
struct dtv_ret64 {
	unsigned long v[8];
};

static void dtv_stub_v(id self, SEL cmd)
{
	(void)self;
	dtv_log_selector(cmd);
}

static long dtv_stub_i(id self, SEL cmd)
{
	(void)self;
	dtv_log_selector(cmd);
	return 0;
}

static float dtv_stub_f(id self, SEL cmd)
{
	(void)self;
	dtv_log_selector(cmd);
	return 0.0f;
}

static double dtv_stub_d(id self, SEL cmd)
{
	(void)self;
	dtv_log_selector(cmd);
	return 0.0;
}

static struct dtv_ret16 dtv_stub_16(id self, SEL cmd)
{
	struct dtv_ret16 r = {{0}};

	(void)self;
	dtv_log_selector(cmd);
	return r;
}

static struct dtv_ret24 dtv_stub_24(id self, SEL cmd)
{
	struct dtv_ret24 r = {{0}};

	(void)self;
	dtv_log_selector(cmd);
	return r;
}

static struct dtv_ret32 dtv_stub_32(id self, SEL cmd)
{
	struct dtv_ret32 r = {{0}};

	(void)self;
	dtv_log_selector(cmd);
	return r;
}

static struct dtv_ret40 dtv_stub_40(id self, SEL cmd)
{
	struct dtv_ret40 r = {{0}};

	(void)self;
	dtv_log_selector(cmd);
	return r;
}

static struct dtv_ret48 dtv_stub_48(id self, SEL cmd)
{
	struct dtv_ret48 r = {{0}};

	(void)self;
	dtv_log_selector(cmd);
	return r;
}

static struct dtv_ret56 dtv_stub_56(id self, SEL cmd)
{
	struct dtv_ret56 r = {{0}};

	(void)self;
	dtv_log_selector(cmd);
	return r;
}

static struct dtv_ret64 dtv_stub_64(id self, SEL cmd)
{
	struct dtv_ret64 r = {{0}};

	(void)self;
	dtv_log_selector(cmd);
	return r;
}

static IMP dtv_stub_for(const char *types)
{
	const char *t = types;
	NSUInteger size = 0;
	NSUInteger align = 0;

	if (t == NULL) {
		return NULL;
	}
	while (*t != '\0' && strchr("rnNoORVA", *t) != NULL) {
		t++;
	}
	switch (*t) {
	case '\0':
		return NULL;
	case 'v':
		return (IMP)dtv_stub_v;
	case 'f':
		return (IMP)dtv_stub_f;
	case 'd':
		return (IMP)dtv_stub_d;
	case '{':
	case '(':
	case '[':
		@try {
			NSGetSizeAndAlignment(t, &size, &align);
		} @catch (NSException *e) {
			(void)e;
			return NULL;
		}
		switch (size) {
		case 1:
		case 2:
		case 4:
		case 8:
		case 16:
			return (IMP)dtv_stub_16;
		case 24:
			return (IMP)dtv_stub_24;
		case 32:
			return (IMP)dtv_stub_32;
		case 40:
			return (IMP)dtv_stub_40;
		case 48:
			return (IMP)dtv_stub_48;
		case 56:
			return (IMP)dtv_stub_56;
		case 64:
			return (IMP)dtv_stub_64;
		default:
			return NULL;
		}
	default:
		return (IMP)dtv_stub_i;
	}
}

struct dtv_visited {
	Protocol *__unsafe_unretained items[32];
	size_t count;
};

static bool dtv_seen_protocol(struct dtv_visited *visited, Protocol *proto)
{
	for (size_t i = 0; i < visited->count; i++) {
		if (visited->items[i] == proto) {
			return true;
		}
	}
	if (visited->count < sizeof(visited->items) / sizeof(visited->items[0])) {
		visited->items[visited->count++] = proto;
	}
	return false;
}

static void dtv_stub_protocol(Class cls, Protocol *proto, int depth, struct dtv_visited *visited)
{
	unsigned n = 0;
	unsigned pn = 0;

	if (proto == NULL || depth > 4 || dtv_seen_protocol(visited, proto)) {
		return;
	}

	struct objc_method_description *req =
	    protocol_copyMethodDescriptionList(proto, YES, YES, &n);
	for (unsigned i = 0; i < n; i++) {
		SEL sel = req[i].name;
		const char *types = req[i].types;

		if (class_getInstanceMethod(cls, sel) != NULL) {
			continue;
		}
		IMP imp = dtv_stub_for(types);
		if (imp == NULL) {
			dtv_log_msg("cannot stub required -%s (return encoding %s)",
				    sel_getName(sel), types != NULL ? types : "?");
			continue;
		}
		(void)class_addMethod(cls, sel, imp, types);
	}
	free(req);

	Protocol *__unsafe_unretained *sub_protos = protocol_copyProtocolList(proto, &pn);
	for (unsigned i = 0; i < pn; i++) {
		dtv_stub_protocol(cls, sub_protos[i], depth + 1, visited);
	}
	free(sub_protos);
}

static void dtv_setup_class(Class cls)
{
	static dispatch_once_t once;

	dispatch_once(&once, ^{
	  Protocol *spi = objc_getProtocol("MTLDeviceSPI");
	  Protocol *dev = objc_getProtocol("MTLDevice");
	  struct dtv_visited visited = {{NULL}, 0};

	  if (spi == NULL) {
		  dtv_log_msg("protocol MTLDeviceSPI not found in runtime");
	  } else if (!class_conformsToProtocol(cls, spi) && !class_addProtocol(cls, spi)) {
		  dtv_log_msg("class_addProtocol(MTLDeviceSPI) refused");
	  }
	  if (dev == NULL) {
		  dtv_log_msg("protocol MTLDevice not found in runtime");
	  } else if (!class_conformsToProtocol(cls, dev) && !class_addProtocol(cls, dev)) {
		  dtv_log_msg("class_addProtocol(MTLDevice) refused");
	  }

	  dtv_stub_protocol(cls, spi, 0, &visited);
	  dtv_stub_protocol(cls, dev, 0, &visited);
	});
}

@implementation DtvMetalDevice

+ (void)load
{
	dtv_setup_class(self);
}

- (instancetype)initWithAcceleratorPort:(io_service_t)port
{
	dtv_log_selector(_cmd);
	dtv_setup_class([self class]);

	self = [super init];
	if (self == nil) {
		return nil;
	}
	_acceleratorService = port;
	if (port != IO_OBJECT_NULL) {
		IOObjectRetain(port);
	}
	return self;
}

- (void)dealloc
{
	if (_acceleratorService != IO_OBJECT_NULL) {
		IOObjectRelease(_acceleratorService);
		_acceleratorService = IO_OBJECT_NULL;
	}
	[super dealloc];
}

- (NSString *)name
{
	dtv_log_selector(_cmd);
	return @"DarwinTV V3D (stub)";
}

/*
 * The index -[_MTLDevice initLimits] and -initGPUFamilySupport switch on. HakiOS swept it on
 * iOS 16.5 (Metal 306.6.4): 0, 1 and 4 to 9 fill the limits table. On tvOS 16.6 (Metal 306.6.6)
 * profiles 0 and 1 abort in initLimits on `_limits.maxColorAttachments > 0`
 * (logs/qemu_20261208-g2b-a-discovery.log, -g2b-b-profile1.log): on tvOS the profile is not an
 * index from 0 but a tvOS feature set, and initLimits (Metal+0x78660) compares it with 30000,
 * 30001, 30002 and 30004 (MTLFeatureSet_tvOS_GPUFamily1_v1 to _v4). The default is 30004,
 * tvOS_GPUFamily1_v4, the newest set of the A8 of the Apple TV HD. The boot argument
 * dtvmetal_profile=N overrides it, so that each profile is measured rather than argued.
 */
- (NSUInteger)featureProfile
{
	static NSUInteger profile = (NSUInteger)-1;

	if (profile == (NSUInteger)-1) {
		char args[1024] = "";
		size_t size = sizeof(args) - 1;
		const char *at;

		profile = 30004;
		if (sysctlbyname("kern.bootargs", args, &size, NULL, 0) == 0 &&
		    (at = strstr(args, "dtvmetal_profile=")) != NULL && (at == args || at[-1] == ' ')) {
			profile = (NSUInteger)strtoul(at + strlen("dtvmetal_profile="), NULL, 10);
		}
		dtv_log_msg("featureProfile %lu", (unsigned long)profile);
	}
	dtv_log_selector(_cmd);
	return profile;
}

/*
 * HakiOS metal_driver.m value: 256 MiB placeholder (must be non-zero for
 * -[_MTLDevice initLimits]).
 */
- (NSUInteger)maxBufferLength
{
	dtv_log_selector(_cmd);
	return (NSUInteger)(256ULL << 20);
}

/*
 * HakiOS metal_driver.m value: featureProfile 0 sets maxVertexAmplificationCount
 * to 1, so only count <= 1 is supported.
 */
- (BOOL)supportsVertexAmplificationCount:(NSUInteger)count
{
	dtv_log_selector(_cmd);
	return count <= 1;
}

@end
