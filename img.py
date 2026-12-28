import sys
from pathlib import Path
sys.path.insert(0,'candidate/hosts/windows')
import stock
stock.native.toolchain()
tree=stock.ROOT/'scratch'
test=(tree/'pkg/ui/win_shell_tests.blood').read_text(encoding='utf8')
pos=test.index('td.join("img_grow.c")')
probe=test[pos:].split('let probe = r##"',1)[1].split('"##',1)[0]
(tree/'img_grow.c').write_text(probe)
stock.run("clang.exe", "-std=c23", "-O1", "-Wall", "-Wextra", "-Wshadow", "-Werror",
          "-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-DUNICODE", "-D_UNICODE", "-DCOBJMACROS",
          "--target=x86_64-pc-windows-msvc", "-I.", "-Ipkg/ui", "-Ipkg/ui/mac", "-Ipkg/ui/win",
          "img_grow.c", "pkg/ui/win/text_win.c",
          "-ld3d12", "-ldxgi", "-ldwrite", "-lole32", "-ldxguid", "-luser32", "-lgdi32",
          "-o", "img_grow.exe", cwd=tree)
stock.run(tree/'img_grow.exe',cwd=tree,timeout=90)
print('UPSTREAM img_grow OK')
pos=test.index('td.join("win_icons.c")')
probe=test[pos:].split('let c_src: str = r##"',1)[1].split('"##',1)[0]
(tree/'win_icons.c').write_text(probe)
stock.run("clang.exe", "-std=c23", "-O1", "-Wall", "-Wextra", "-Wshadow", "-Werror",
          "-DWIN32_LEAN_AND_MEAN", "-DNOMINMAX", "-DUNICODE", "-D_UNICODE", "-DCOBJMACROS",
          "--target=x86_64-pc-windows-msvc", "-I.", "-Ipkg/ui", "-Ipkg/ui/mac", "-Ipkg/ui/win",
          "pkg/ui/win/d3d12_win.c", "pkg/ui/win/text_win.c", "pkg/ui/win/shell_win.c",
          "pkg/ui/win/uia_win.c", "win_icons.c",
          "-ld3d12", "-ldxgi", "-ldwrite", "-ldcomp", "-ldwmapi", "-limm32",
          "-lole32", "-loleaut32", "-ldxguid", "-luser32", "-lgdi32",
          "-o", "win_icons.exe", cwd=tree)
stock.run(tree/'win_icons.exe',cwd=tree,timeout=90)
print('UPSTREAM win_icons OK')
