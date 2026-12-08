/*
 * triangle.metal — minimal vertex + fragment shaders for dtv-metal-triangle
 * (ADR 0013, step 2).
 *
 * Copyright (c) 2026 DarwinTV contributors
 * SPDX-License-Identifier: MIT
 */

#include <metal_stdlib>
using namespace metal;

struct TriangleOut {
	float4 position [[position]];
};

vertex TriangleOut triangle_vertex(uint vid [[vertex_id]],
				   constant float4 *positions [[buffer(0)]])
{
	TriangleOut out;
	out.position = positions[vid];
	return out;
}

fragment float4 triangle_fragment()
{
	/* Orange (R=1.0, G=0.5, B=0.0, A=1.0): distinct R/G/B catches BGRA channel swaps. */
	return float4(1.0f, 0.5f, 0.0f, 1.0f);
}
