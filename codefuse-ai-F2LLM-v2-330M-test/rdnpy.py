from pathlib import Path
fp=Path(__file__)
print(fp)
import os
a=os.getcwd()

b=Path(a)
print(list(b.parent.iterdir()))

import platform

print(platform.python_version())          # '3.11.5'
print(platform.python_version_tuple())    # ('3', '11', '5')