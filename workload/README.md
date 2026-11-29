# workload：程序负载与镜像

| 文件 | 说明 | PASS 判定 |
|---|---|---|
| programs/smoke1.asm/.img | 算术+访存+分支自检（asm_min.py 手工汇编，已人工核验机器码） | dmem[0x80]==12 且 dmem[0x88]==0x55AA55AA |
| dhrystone.img | riscv-pk 风格 Dhrystone 镜像（与 essent r18 基准同一镜像 md5=2cb9c41b…），装载基址 0x80000000 | htif syscall（sys_exit(0) → tohost=(0<<1)|1）；驱动需 htif syscall handler（sys_write/sys_exit + fromhost ack） |
| tools/asm_min.py | 最小 RV64IM 汇编器（li/add/sw/jal/b 字集；无重定位零链接） | — |

装载协议（tile dbg 口）：rst=1 期间 dbg_d_wvalid=1 逐 8B 写 dmem（字节偏移地址）；dbg_d_raddr 组合回读。
