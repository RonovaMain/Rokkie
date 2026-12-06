"""Генерирует build/version_info.txt (свойства файла Rokkie.exe) для PyInstaller."""
import os
import re
import sys

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                 VarFileInfo, VarStruct, VSVersionInfo)

ver = sys.argv[1] if len(sys.argv) > 1 else "1.0.0"
nums = [int(x) for x in re.findall(r"\d+", ver)[:4]]
nums += [0] * (4 - len(nums))
tup = tuple(nums)
vi = VSVersionInfo(
    ffi=FixedFileInfo(filevers=tup, prodvers=tup, mask=0x3F, flags=0x0, OS=0x40004,
                      fileType=0x1, subtype=0x0, date=(0, 0)),
    kids=[
        StringFileInfo([StringTable("040904B0", [
            StringStruct("CompanyName", "RonovaDev"),
            StringStruct("FileDescription", "Rokkie — утилита обслуживания Windows"),
            StringStruct("FileVersion", ".".join(map(str, tup))),
            StringStruct("InternalName", "Rokkie"),
            StringStruct("LegalCopyright", "RonovaDev"),
            StringStruct("OriginalFilename", "Rokkie.exe"),
            StringStruct("ProductName", "Rokkie"),
            StringStruct("ProductVersion", ver),
        ])]),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)
os.makedirs("build", exist_ok=True)
with open(os.path.join("build", "version_info.txt"), "w", encoding="utf-8") as f:
    f.write(str(vi))
print("version_info.txt for", ver)
