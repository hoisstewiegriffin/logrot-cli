# logrot-cli

Rotate nginx access logs by size, gzip the closed files, and keep the newest archives.

```
python -m logrot --dir /var/log/nginx --max-bytes 10M --keep 7
```
