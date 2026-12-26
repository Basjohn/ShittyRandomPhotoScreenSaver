// Recipes compiled in a process that has nothing but a device (ABI 92; Docs/Tasks/Design/Shader_Preparation.md): no
// window, no Qt Quick, no content. What it compiles lies in the driver's own store, for the next process of the same
// file name; it reads and writes no file of ours, and loses the compile in flight when it is killed.
//
// - One preparer a process, used on the thread that opened it. It needs the process's Vulkan instance
//   (vulkan_context.h) and with it Qt's application object; the device is chosen as a windowless host's is.
// - It compiles on Qt's own queue of that device, on which nothing is submitted, so a card with one queue will do.
// - One recipe a call, checked, supplied and made as a compile thread does it for a list (PrimeWorkshop, pipeline_prime.h).
// - On Qt's Null backend (a harness's, ABI 93) the same steps need no device and no driver, so what a damaged recipe
//   meets is tested without a card (tests/test_native_core_pipelines.py).
#pragma once

#include "pipeline_prime.h"

#include <QtCore/QJsonObject>
#include <QtCore/QString>

namespace srpss_core {

// The head of the lists that hold here (pipelineHeadJson), or empty with the reason. An open one is kept, whichever.
QJsonObject openPipelinePreparer(bool nullBackend, QString *error);

struct PreparedRecipe
{
    PrimeState state = PrimeState::Skipped;  // Primed, Skipped (`why`: nothing was asked of the driver) or Failed
    double ms = 0.0;
    QString why;
};
// False with the reason: no preparer is open on this thread.
bool prepareRecipe(const ListedRecipe &listed, PreparedRecipe *out, QString *error);
// The device goes with it. Nothing where none is open; false where it is another thread's.
bool closePipelinePreparer(QString *error);

} // namespace srpss_core
