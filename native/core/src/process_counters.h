// The process's counters for lifecycle proofs (the N0.6 owners round's readings): handles, GDI and USER objects,
// threads, private bytes and working set. Read on demand only; nothing runs at rest.
#pragma once

#include <QtCore/QByteArray>

namespace srpss_core {

// Windows: handles, gdi_objects, user_objects, threads, private_mib, working_set_mib (unchanged).
// Linux: platform plus metrics, each with state/value/unit/source and an error/unsupported reason.
// private_resident_mib is Private_Clean + Private_Dirty + Private_Hugetlb; it is not Windows private commit.
QByteArray processCountersJson();

} // namespace srpss_core
