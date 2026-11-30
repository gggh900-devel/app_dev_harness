set -x

function store_sudo_pw() {
    # input: none — this function takes no parameters.
    # output: none — this function returns no value to the caller.

    if [[ ! -f /tmp/sudo_pw.aes ]] ; then

        #
        # Test the password early_query passed in SUDO_PW.
        # sudo -S -k true accepts it. A correct password is encrypted to /tmp/sudo_pw.aes.
        # A wrong password leaves the file missing so early_query can ask again.
        #

        if printf '%s\n' "$SUDO_PW" | sudo -S -p '' -k true ; then
            printf '%s' "$SUDO_PW" | openssl enc -aes-256-cbc -pbkdf2 -pass pass: -out /tmp/sudo_pw.aes
        fi
    fi
}

LOG_DIR=log
mkdir -p "$LOG_DIR"
idx=0
LIMIT=10
while [[ $idx -lt $LIMIT ]] ; do
    idx=$((idx + 1))
    none_exist=1
    for FILENAME in setup build run; do
        if [[ -f $LOG_DIR/$FILENAME-$idx.log ]] ; then
            none_exist=0
            continue 
        fi
    done
    if [[ $none_exist -eq 1 ]] ; then break ; fi
done 

RUN_PY="run"
while [[ $# -gt 0 ]]; do
    case "$1" in
    --norun=*)
        RUN_PY=""
        ;;
    --sudo=*)
        LINUX_INIT_CMDLINE_SUDO_PW="${1#--sudo=}"
        LINUX_INIT_CMDLINE_SUDO_PW_SET=1
        ;;
    *)
        echo "linuxinit.sh: unknown option: $1" >&2
        echo "Try 'linuxinit.sh --help' for usage." >&2
        exit 1
        ;;
    esac
    shift
done


if [[ ! -f /tmp/sudo_pw.aes ]] ; then
    sudo_pw_try=0
    CONFIG_SUDO_PW_RETRY=3
    while [[ $sudo_pw_try -lt $CONFIG_SUDO_PW_RETRY ]] ; do
        if [[ $LINUX_INIT_CMDLINE_SUDO_PW_SET -eq 1 ]] ; then
            SUDO_PW="$LINUX_INIT_CMDLINE_SUDO_PW"
        else
        echo "sudo password:"
        read -s SUDO_PW
        fi
        store_sudo_pw
        if [[ -f /tmp/sudo_pw.aes ]] ; then
            break
        fi
        sudo_pw_try=$((sudo_pw_try + 1))
    done
    if [[ ! -f /tmp/sudo_pw.aes ]] ; then
        echo "linuxinit.sh: sudo password failed ${CONFIG_SUDO_PW_RETRY} times" >&2
        exit 1
    fi
fi
if [[ $idx -eq $LIMIT ]] ; then exit 1; fi

for i in setup build $RUN_PY ; do
    [[ -f $i-$idx.log ]] && exit 1 
     ./$i.py 2>&1 | tee log/$i-$idx.log
    [[ ${PIPESTATUS[0]} -eq 0 ]] || exit 1
done
