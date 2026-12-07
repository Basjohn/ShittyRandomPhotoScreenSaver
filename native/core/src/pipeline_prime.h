// First pipeline creates off the render thread (Current_Plan.md step 6, "First pipeline creates off the render thread";
// D9 point 2, consumer (b); R-281).
//
// Rung 1, the feasibility self-test (harness only, GPU): whether a pipeline the driver compiled on one QRhi makes the
// same pipeline's create on ANOTHER QRhi of the same device fast. Each QRhi has its own VkPipelineCache, so only the
// driver's own cache can carry the compile across; that is what the job thread's prime (rung 2) relies on, since the
// window's QRhi (Qt Quick's, on the render thread) and the job QRhi never share a pipeline cache.
//
// The probe makes its own device (VulkanDevice::create on the process instance, no window) and two QRhis on it, at the
// job queue (queue 1 of Qt's family, where it exists) and at queue 0, the job QRhi's and the window QRhi's forms. They
// create pipelines and nothing else: no frame, no submission. A pipeline is a real pack's vertex and fragment stages
// (`vertexQsb`, `fragmentQsb`: serialized QShaders) with the pipeline state a mode pass has, over a render target of the
// fragment's outputs (the format and sample count of the options) with depth, a binding set laid out from both stages'
// reflection over stand-in resources, and one vertex binding per input. Every SPIR-V in a stage is salted so that no
// cache has seen it: its generator word, a debug string, and the low mantissa bit of each 32-bit float constant
// (the bytes and the code differ; a probe's output is never drawn). Steps, each timed around the create alone:
//   cold_a_on_job      salt A on the job-form QRhi: the cold compile;
//   a_on_window        salt A on the window-form QRhi (its own empty pipeline cache): the question;
//   cold_b_on_window   salt B on the window-form QRhi: the control, a cold compile there;
//   b_on_job           salt B on the job-form QRhi;
//   a_on_job_again     salt A on the job-form QRhi again (its own cache: the floor);
//   unsalted_on_window the pack as shipped (the caches of earlier runs).
// `optionsJson`: {"format": "rgba8"|"rgba16f", "samples": n, "salt": n (0: random)}. One JSON object: the device, the
// reflection the pipeline was built from, every step's milliseconds and result, and the verdict figures.
#pragma once

#include <QtCore/QByteArray>

namespace srpss_core {

// Any thread (it makes and uses its own device and QRhis); the process instance must exist.
QByteArray pipelinePrimeProbeJson(const QByteArray &vertexQsb, const QByteArray &fragmentQsb,
                                  const QByteArray &optionsJson);

} // namespace srpss_core
