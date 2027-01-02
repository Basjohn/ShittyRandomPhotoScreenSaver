#pragma once

#include <optional>
#include <string>

namespace srpss_audio {

// A name of a file is no text. Windows allows half of a letter in one (a surrogate that stands alone), and every name has to
// open. So it travels as UTF-8 in which such a half is written like any other letter, as Python's os.fsencode writes it, and
// these two make Windows' own name of it again. Everything that opens a file comes through openFile(), and that through here.
// On Linux a name is bytes, and they go to the system as they are.

// The name in letters of 16 bits, unit for unit as Windows has it. Nothing: these bytes are no such text.
std::optional<std::u16string> wideName(const std::string &path);

// The same place in Windows' long form, which has no limit of 260 letters and in which every name is taken word by word: a
// name may end with a dot or a space, and one that is called like a device (CON, AUX) is a file. Windows no longer tidies up
// behind such a form, so "/", "." and ".." are resolved here. `here`: the folder that a name counts from which says none.
std::u16string longName(const std::u16string &path, const std::u16string &here);

} // namespace srpss_audio
