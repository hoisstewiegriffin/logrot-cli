# logrot-cli

Rotate nginx access logs by size, gzip the closed files, and keep the newest
archives around. Pure Python, no dependencies.

## Quick start

```
python -m logrot --dir /var/log/nginx --max-bytes 10M --keep 7
```

Sample run:

```
$ python -m logrot --dir ./fixtures --max-bytes 2048 --keep 3
rotated fixtures/access.log (4.1 KiB) -> fixtures/access.log.1.gz
pruned access.log.4.gz
done: 1 rotated, 1 pruned, 2 untouched
```

## How it works

1. Every regular file in `--dir` is stat'ed; anything below `--max-bytes` is left alone.
2. Archives shift up by one (`access.log.1.gz` becomes `access.log.2.gz`); anything past `--keep` is dropped.
3. The live file is gzipped into `access.log.1.gz` and removed.
4. With `--dry-run` the plan is printed and nothing touches disk.

`--max-bytes` accepts plain bytes or a `k`/`m`/`g` suffix.

## Options

| flag | default | meaning |
| --- | --- | --- |
| `--dir` | required | directory holding the logs |
| `--max-bytes` | `10485760` | rotate at or above this size |
| `--keep` | `7` | archives to retain per log file |
| `--dry-run` | off | print the plan only |
| `--json` | off | machine readable summary |

Exit codes: `0` clean run, `2` bad arguments or unreadable directory.

## Output

Text mode prints one line per action. JSON mode emits:

```json
{
  "rotated": [{"path": "access.log", "size": 4196, "archive": "access.log.1.gz"}],
  "planned": [],
  "pruned": [],
  "skipped": 2
}
```

## Development

```
git clone https://github.com/hoisstewiegriffin/logrot-cli
python -m unittest discover -s tests -v
```

Stdlib only, Python 3.10+.

## Limits

Rotation is per file and single process. A writer holding the old inode keeps
writing to the unlinked file, so pair this with a log reopen or run it from a
timer. There is no compression level tuning and no date based naming.
