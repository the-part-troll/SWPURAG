import numpy as np

arr = np.load(r"P:\SWPURAG\shibing624-text2vec-base-chinese-test\embedding-results\corpus-20261210-141632-u62m0a19\vectors.npy", mmap_mode="r")
# 之后像普通数组一样用，按需读取
print(arr.shape)