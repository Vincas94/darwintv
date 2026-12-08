/*
 * dtv_metal_triangle.m — draw one triangle through Metal into a 64x64 BGRA8Unorm
 * texture, read it back with -getBytes:, and verify centre vs. corner pixels
 * (ADR 0013, step 2).
 *
 * Written for DarwinTV following the structure of oosexgang/hakios-xnu-kernel's
 * metal_drv_test.m triangle test.
 *
 * Exit codes:
 *   0  triangle drawn and centre/corner pixel checks passed
 *   1  draw completed, but readback pixels differed from expected values
 *   2  device/library/pipeline/draw refused or unavailable (no crash)
 *
 * Copyright (c) 2026 DarwinTV contributors
 * SPDX-License-Identifier: MIT
 */

#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <unistd.h>

/*
 * Every line goes, written whole with write(2) on a descriptor of our own, to the console, and to
 * stdout when stdout is not a terminal: under QEMU the job's stdout is /dev/console as launchd opened it, and its lines after
 * the device was made were lost while the console was busy (logs/qemu_20261208-g2b-e-*.log); the
 * device's own lines, written that way, were not.
 */
static void
dtv_say(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void
dtv_say(const char *fmt, ...)
{
	static int console = -2;
	char line[512];
	va_list ap;
	size_t len, done = 0;

	va_start(ap, fmt);
	vsnprintf(line, sizeof(line), fmt, ap);
	va_end(ap);
	if (!isatty(STDOUT_FILENO)) {
		fputs(line, stdout);
		fflush(stdout);
	}
	if (console == -2) {
		console = open("/dev/console", O_WRONLY | O_NOCTTY | O_CLOEXEC);
	}
	len = strlen(line);
	while (console >= 0 && done < len) {
		ssize_t n = write(console, line + done, len - done);
		if (n > 0) {
			done += (size_t)n;
		} else if (n < 0 && errno != EAGAIN && errno != EINTR) {
			break;
		} else {
			usleep(10000);
		}
	}
}
#define printf(...) dtv_say(__VA_ARGS__)

/*
 * The bundle is named on IOAcceleratorES for the time of the run, as dtv-metal-probe does: our
 * kernel (patch 0071, dtvmetal=1) publishes the service with no Metal property, so that no
 * daemon takes this device before it can draw.  IOKit's header is not in the AppleTVOS SDK.
 */
typedef mach_port_t io_object_t;
typedef io_object_t io_service_t;
extern CFMutableDictionaryRef IOServiceMatching(const char *name);
extern io_service_t IOServiceGetMatchingService(mach_port_t mainPort, CFDictionaryRef matching);
extern kern_return_t IOObjectRelease(io_object_t object);
extern kern_return_t dtv_triangle_set_cf_properties(io_object_t entry, CFTypeRef properties)
	__asm("_IORegistryEntrySetCFProperties");

/* Sets (on) or removes (off) the two names; says what the kernel answered. */
static void
name_bundle(BOOL on)
{
	CFMutableDictionaryRef match = IOServiceMatching("IOAcceleratorES");
	io_service_t service = match != NULL ? IOServiceGetMatchingService(MACH_PORT_NULL, match) : 0;

	if (service == 0) {
		printf("dtv-metal-triangle: no IOAcceleratorES service: Metal will find no device\n");
		return;
	}
	NSDictionary *props = @{
		@"MetalPluginName" : on ? @"DtvMetal" : @"",
		@"MetalPluginClassName" : on ? @"DtvMetalDevice" : @"",
	};
	kern_return_t kr = dtv_triangle_set_cf_properties(service, (__bridge CFTypeRef)props);
	printf("dtv-metal-triangle: %s the bundle on IOAcceleratorES -> kern_return_t=%#x\n",
	       on ? "named" : "unnamed", (unsigned)kr);
	IOObjectRelease(service);
}

#define DTV_DEFAULT_METALLIB "/usr/local/share/dtv-metal/triangle.metallib"
#define DTV_TEX_SIZE         64u

static int
abs_diff(uint8_t a, uint8_t b)
{
	return a > b ? (int)(a - b) : (int)(b - a);
}

static BOOL
pixel_matches(const uint8_t px[4], uint8_t b, uint8_t g, uint8_t r, uint8_t a, int tol)
{
	return abs_diff(px[0], b) <= tol && abs_diff(px[1], g) <= tol &&
	       abs_diff(px[2], r) <= tol && abs_diff(px[3], a) <= tol;
}

static void
usage(void)
{
	printf("Usage: dtv-metal-triangle [METALLIB_PATH]\n"
	       "Default metallib: %s\n",
	       DTV_DEFAULT_METALLIB);
}

static int
run_triangle(const char *lib_path)
{
	id<MTLDevice> device = MTLCreateSystemDefaultDevice();
	if (device == nil) {
		printf("dtv-metal-triangle: refused: MTLCreateSystemDefaultDevice() returned nil\n");
		return 2;
	}
	const char *cls = class_getName(object_getClass(device));
	NSString *devName = [device name];
	printf("dtv-metal-triangle: device class=%s name=\"%s\"\n",
	       cls != NULL ? cls : "(null)",
	       devName != nil ? [devName UTF8String] : "(nil)");

	NSError *error = nil;
	NSURL *libURL = [NSURL fileURLWithPath:[NSString stringWithUTF8String:lib_path]];
	id<MTLLibrary> library = [device newLibraryWithURL:libURL error:&error];
	if (library == nil) {
		printf("dtv-metal-triangle: refused: newLibraryWithURL(%s) failed: %s\n",
		       lib_path,
		       error != nil ? [[error localizedDescription] UTF8String] : "unknown error");
		[device release];
		return 2;
	}
	printf("dtv-metal-triangle: loaded library %s\n", lib_path);

	id<MTLFunction> vfn = [library newFunctionWithName:@"triangle_vertex"];
	id<MTLFunction> ffn = [library newFunctionWithName:@"triangle_fragment"];
	if (vfn == nil || ffn == nil) {
		printf("dtv-metal-triangle: refused: missing shader function (%s=%s %s=%s)\n",
		       "triangle_vertex", vfn != nil ? "ok" : "nil",
		       "triangle_fragment", ffn != nil ? "ok" : "nil");
		[vfn release];
		[ffn release];
		[library release];
		[device release];
		return 2;
	}

	MTLRenderPipelineDescriptor *pdesc = [[MTLRenderPipelineDescriptor alloc] init];
	[pdesc setLabel:@"dtv-metal-triangle"];
	[pdesc setVertexFunction:vfn];
	[pdesc setFragmentFunction:ffn];
	[[[pdesc colorAttachments] objectAtIndexedSubscript:0]
	    setPixelFormat:MTLPixelFormatBGRA8Unorm];

	error = nil;
	id<MTLRenderPipelineState> pipeline =
	    [device newRenderPipelineStateWithDescriptor:pdesc error:&error];
	[pdesc release];
	[vfn release];
	[ffn release];
	[library release];
	if (pipeline == nil) {
		printf("dtv-metal-triangle: refused: newRenderPipelineStateWithDescriptor failed: %s\n",
		       error != nil ? [[error localizedDescription] UTF8String] : "unknown error");
		[device release];
		return 2;
	}
	printf("dtv-metal-triangle: render pipeline created\n");

	/*
	 * Triangle centred over NDC (0, 0), spanning [-0.6, 0.6] x [-0.6, 0.6]:
	 * pixel (32, 32) is strictly inside regardless of Y orientation, and all
	 * four corners (0,0), (63,0), (0,63), (63,63) are strictly outside.
	 */
	static const float vertices[3][4] = {
		{  0.0f,  0.6f, 0.0f, 1.0f },
		{ -0.6f, -0.6f, 0.0f, 1.0f },
		{  0.6f, -0.6f, 0.0f, 1.0f },
	};
	id<MTLBuffer> vbuf = [device newBufferWithBytes:vertices
						 length:sizeof(vertices)
						options:MTLResourceStorageModeShared];
	if (vbuf == nil) {
		printf("dtv-metal-triangle: refused: newBufferWithBytes failed\n");
		[pipeline release];
		[device release];
		return 2;
	}

	MTLTextureDescriptor *tdesc =
	    [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
							       width:DTV_TEX_SIZE
							      height:DTV_TEX_SIZE
							   mipmapped:NO];
	[tdesc setUsage:MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead];
	id<MTLTexture> tex = [device newTextureWithDescriptor:tdesc];
	if (tex == nil) {
		printf("dtv-metal-triangle: refused: newTextureWithDescriptor(64x64 BGRA8Unorm) failed\n");
		[vbuf release];
		[pipeline release];
		[device release];
		return 2;
	}

	id<MTLCommandQueue> queue = [device newCommandQueue];
	if (queue == nil) {
		printf("dtv-metal-triangle: refused: newCommandQueue returned nil\n");
		[tex release];
		[vbuf release];
		[pipeline release];
		[device release];
		return 2;
	}

	id<MTLCommandBuffer> cmd = [queue commandBuffer];
	if (cmd == nil) {
		printf("dtv-metal-triangle: refused: commandBuffer returned nil\n");
		[queue release];
		[tex release];
		[vbuf release];
		[pipeline release];
		[device release];
		return 2;
	}

	MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
	MTLRenderPassColorAttachmentDescriptor *att =
	    [[rpd colorAttachments] objectAtIndexedSubscript:0];
	[att setTexture:tex];
	[att setLoadAction:MTLLoadActionClear];
	[att setStoreAction:MTLStoreActionStore];
	[att setClearColor:MTLClearColorMake(0.0, 0.0, 0.0, 1.0)];

	id<MTLRenderCommandEncoder> enc = [cmd renderCommandEncoderWithDescriptor:rpd];
	if (enc == nil) {
		printf("dtv-metal-triangle: refused: renderCommandEncoderWithDescriptor returned nil\n");
		[queue release];
		[tex release];
		[vbuf release];
		[pipeline release];
		[device release];
		return 2;
	}

	[enc setRenderPipelineState:pipeline];
	[enc setVertexBuffer:vbuf offset:0 atIndex:0];
	[enc drawPrimitives:MTLPrimitiveTypeTriangle vertexStart:0 vertexCount:3];
	[enc endEncoding];

	[cmd commit];
	[cmd waitUntilCompleted];

	MTLCommandBufferStatus status = [cmd status];
	NSError *cmdErr = [cmd error];
	if (status != MTLCommandBufferStatusCompleted || cmdErr != nil) {
		printf("dtv-metal-triangle: refused: command buffer status=%lu error=%s\n",
		       (unsigned long)status,
		       cmdErr != nil ? [[cmdErr localizedDescription] UTF8String] : "(none)");
		[queue release];
		[tex release];
		[vbuf release];
		[pipeline release];
		[device release];
		return 2;
	}

	/* Seed readback buffer with non-zero sentinel so a no-op getBytes: is caught. */
	uint8_t pixels[DTV_TEX_SIZE * DTV_TEX_SIZE * 4];
	memset(pixels, 0x5a, sizeof(pixels));
	[tex getBytes:pixels
	  bytesPerRow:DTV_TEX_SIZE * 4
	   fromRegion:MTLRegionMake2D(0, 0, DTV_TEX_SIZE, DTV_TEX_SIZE)
	  mipmapLevel:0];

	const uint8_t *center = &pixels[(32u * DTV_TEX_SIZE + 32u) * 4u];
	const struct {
		const char *name;
		unsigned x, y;
	} corners[4] = {
		{ "top-left(0,0)", 0u, 0u },
		{ "top-right(63,0)", DTV_TEX_SIZE - 1u, 0u },
		{ "bottom-left(0,63)", 0u, DTV_TEX_SIZE - 1u },
		{ "bottom-right(63,63)", DTV_TEX_SIZE - 1u, DTV_TEX_SIZE - 1u },
	};

	printf("dtv-metal-triangle: center(32,32) BGRA=(%u,%u,%u,%u) expected=(0,128,255,255)\n",
	       center[0], center[1], center[2], center[3]);

	int mismatches = 0;
	if (!pixel_matches(center, 0, 128, 255, 255, 2)) {
		printf("dtv-metal-triangle: mismatch: center(32,32) got BGRA=(%u,%u,%u,%u), "
		       "expected BGRA=(0,128+-2,255,255)\n",
		       center[0], center[1], center[2], center[3]);
		mismatches++;
	}

	for (unsigned i = 0; i < 4; i++) {
		const uint8_t *c = &pixels[(corners[i].y * DTV_TEX_SIZE + corners[i].x) * 4u];
		printf("dtv-metal-triangle: corner %s BGRA=(%u,%u,%u,%u) expected=(0,0,0,255)\n",
		       corners[i].name, c[0], c[1], c[2], c[3]);
		if (!pixel_matches(c, 0, 0, 0, 255, 1)) {
			printf("dtv-metal-triangle: mismatch: corner %s got BGRA=(%u,%u,%u,%u), "
			       "expected BGRA=(0,0,0,255)\n",
			       corners[i].name, c[0], c[1], c[2], c[3]);
			mismatches++;
		}
	}

	[queue release];
	[tex release];
	[vbuf release];
	[pipeline release];
	[device release];

	if (mismatches != 0) {
		printf("dtv-metal-triangle: failed (%d mismatch%s)\n",
		       mismatches, mismatches == 1 ? "" : "es");
		return 1;
	}
	printf("dtv-metal-triangle: ok\n");
	return 0;
}

int
main(int argc, char **argv)
{
	setvbuf(stdout, NULL, _IOLBF, 0);
	setvbuf(stderr, NULL, _IONBF, 0);

	const char *lib_path = DTV_DEFAULT_METALLIB;
	if (argc > 1) {
		if (strcmp(argv[1], "-h") == 0 || strcmp(argv[1], "--help") == 0) {
			usage();
			return 0;
		}
		lib_path = argv[1];
	}

	@autoreleasepool {
		int rc;

		name_bundle(YES);
		@try {
			rc = run_triangle(lib_path);
		} @catch (NSException *ex) {
			printf("dtv-metal-triangle: refused: NSException %s: %s\n",
			       [[ex name] UTF8String], [[ex reason] UTF8String]);
			rc = 2;
		}
		name_bundle(NO);
		return rc;
	}
}
