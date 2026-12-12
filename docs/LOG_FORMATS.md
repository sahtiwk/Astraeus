# Log format coverage

| Format | Recognized layout | Detection |
| --- | --- | --- |
| ISO text / HDFS | Existing timestamp, severity, service and stack trace conventions | Severity and time grouped by service |
| Python JSONL | timestamp/time/asctime/created, levelname/levelno, name, message and exc_text | Severity |
| Pino JSONL | Epoch milliseconds in time, numeric level, name, msg and err.stack or err.message | Severity |
| HTTP access | Common or combined Apache/Nginx layouts with offset and HTTP status | At least three 5xx responses within one 60-second group in a file |
| RFC 5424 syslog | Version 1, explicit time zone, PRI, host, app and structured-data envelope | Syslog severity grouped by host and app |

Auto recognizes each record. Select a format in Import options to constrain
recognition for the next file or folder import. Mixed and unparsed counts,
parser warnings, rejected files and evidence line ranges appear after import.
Legacy syslog dates without a year or offset remain unparsed. HTTP 4xx rows
remain visible in the preview. Folder input accepts log, txt, JSONL, JSON and
syslog files. JSON files must contain newline-delimited objects.
