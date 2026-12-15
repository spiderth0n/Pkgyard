import sys

from . import hello

print(hello(sys.argv[1] if len(sys.argv) > 1 else "world"))
