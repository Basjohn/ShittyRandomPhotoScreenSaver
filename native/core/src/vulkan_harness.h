// Vulkan failing on purpose, for the checks: a submit answered as lost, a device that cannot be made, a list of
// extensions that fails, a message about a call of ours. The product arms none of it (module_harness.cpp and
// host_adapter.h injectDeviceLoss do); vulkan_context.cpp asks here at the three places a driver could fail.
#pragma once

#include <QtCore/QByteArray>
#include <QtCore/QJsonObject>
#include <QtCore/QString>

namespace srpss_core {

// N3.6, checkpoint audit 11 (no environment variable is read or set): the device-loss proofs on a real loss Qt's own
// QRhi reports, with no TDR.
// M1: Qt's queue of `device` (queue 0 of `family`) answers its next vkQueueSubmit with VK_ERROR_DEVICE_LOST (`sticky`:
// every later one too, as a really lost device does, until the device is destroyed). It goes through the adopting
// instance's device-function table, the one Qt's QRhi submits through (QVulkanDeviceFunctions, its private part from
// Qt6::GuiPrivate), so QRhi itself sets deviceLost; the job queue (queue 1) is untouched. Any thread, between frames.
// False with the reason when the table's vkQueueSubmit is not found exactly once, or another device is armed.
bool injectSubmitLoss(quint64 device, quint32 family, bool sticky, QString *error);
// The injection's counts: armed, sticky, injected (submits answered lost), forwarded (passed to the driver).
QJsonObject submitLossJson();
// M2: the next `count` VulkanDevice::create calls fail as a failed vkCreateDevice does (the reason says forced). 0 stops.
void setDeviceCreateFailures(int count);
// remaining (failures still to come) and forced (creations failed so far).
QJsonObject deviceCreateFailuresJson();
// ABI 90: the next `failures` lists of extensions (the instance's, the validation layer's, a device's) fail, and the next
// `incomplete` answers of such a list say VK_INCOMPLETE, as one that grew between its two calls does. 0 stops, below 0
// leaves as it is.
void setExtensionListFailures(int failures, int incomplete);
// "failures" and "incomplete", each with remaining and forced.
QJsonObject extensionListFailuresJson();

// ABI 102: our own module hands the process instance's messenger an error of this id and text, as the layer would about a
// call of ours. False where there is no instance, or none that takes messages.
bool submitValidationMessage(const QByteArray &id, const QByteArray &text);

// vulkan_context.cpp's questions: whether this creation, or this list, is one of those that fail now (each answer true is
// one spent). A device's own destruction takes an armed loss with it, before resetDeviceFunctions frees the table.
bool takeDeviceCreateFailure();
bool takeExtensionListFailure();
bool takeExtensionListIncomplete();
void disarmSubmitLoss(quint64 device);

} // namespace srpss_core
