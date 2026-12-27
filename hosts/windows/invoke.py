from contextlib import ExitStack
import ctypes as c
import os
import sys
from uuid import UUID


class Variant(c.Structure):
    _fields_ = [("kind", c.c_ushort), ("reserved", c.c_ushort * 3),
                ("value", c.c_void_p), ("extra", c.c_void_p)]


def guid(value):
    return (c.c_byte * 16).from_buffer_copy(UUID(value).bytes_le)


def invoke(hwnd, name):
    ole = c.OleDLL("ole32")
    strings = c.WinDLL("oleaut32")
    strings.SysAllocString.argtypes = [c.c_wchar_p]
    strings.SysAllocString.restype = c.c_void_p
    strings.SysFreeString.argtypes = [c.c_void_p]
    strings.SysFreeString.restype = None
    with ExitStack() as stack:
        def call(obj, index, method, *args):
            prototype = c.WINFUNCTYPE(c.HRESULT, *(type(arg) for arg in args))
            prototype(index, method)(obj, *args)

        def acquire(obj, index, method, *args):
            result = c.c_void_p()
            call(obj, index, method, *args, c.pointer(result))
            if not result:
                raise ValueError(f"{method} returned no object")
            stack.callback(c.WINFUNCTYPE(c.c_ulong)(2, "Release"), result)
            return result

        ole.CoInitializeEx(None, 0)
        stack.callback(c.WinDLL("ole32").CoUninitialize)
        client = c.c_void_p()
        clsid = guid("ff48dba4-60ef-4201-aa87-54103eef594e")
        iid = guid("30cbe57d-d9d0-452a-ab13-7ac5ac4825ee")
        ole.CoCreateInstance(clsid, None, 1, iid, c.byref(client))
        stack.callback(c.WINFUNCTYPE(c.c_ulong)(2, "Release"), client)
        root = acquire(client, 6, "ElementFromHandle", c.c_void_p(hwnd))
        label = strings.SysAllocString(name)
        if not label:
            raise MemoryError()
        stack.callback(strings.SysFreeString, label)
        named = acquire(client, 23, "CreatePropertyCondition", c.c_int(30005), Variant(kind=8, value=label))
        button = acquire(client, 23, "CreatePropertyCondition", c.c_int(30003), Variant(kind=3, value=50000))
        condition = acquire(client, 25, "CreateAndCondition", named, button)
        matches = acquire(root, 6, "FindAll", c.c_int(4), condition)
        count = c.c_int()
        call(matches, 3, "get_Length", c.pointer(count))
        if count.value != 1:
            raise ValueError("Expected one accessible button")
        element = acquire(matches, 4, "GetElement", c.c_int(0))
        pattern = guid("fb377fbe-8ea6-46d5-9c73-6499642d3059")
        action = acquire(element, 14, "GetCurrentPatternAs", c.c_int(10000), c.pointer(pattern))
        call(action, 3, "Invoke")


if __name__ == "__main__":
    try:
        invoke(int(sys.argv[1]), os.environ["APP_CONTROL"])
    except (OSError, ValueError) as error:
        sys.exit(str(error))
