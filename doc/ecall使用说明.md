# ecall userspace client

RISC-V static build of the `easy_shell` test client.  It talks to
`/dev/ecall_tty0` created by `drivers/mntn/easy_shell.c`.

```sh
make
# binary: ./ecall
```

Examples on the board:

```sh
insmod /usr/lib/modules/$(uname -r)/extra/easy_shell.ko
ecall help
ecall debug jiffies          # read a kernel variable
ecall str lkup jiffies       # call lkup("jiffies")
```

`ecall debug <symbol>` reads a variable; `ecall <func> args...` calls a
function.  This is a debug interface and can crash the kernel if used with
wrong arguments.
