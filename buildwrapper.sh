set -x
LOG_DIR=log
mkdir -p "$LOG_DIR"
idx=0
LIMIT=5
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

if [[ $idx -eq $LIMIT ]] ; then exit 1; fi

for i in setup build run ; do
    [[ -f $i-$idx.log ]] && exit 1 
    echo ./$i.py 2>&1 | tee log/$i-$idx.log
    [[ $? -eq 0 ]] || exit 1
done
