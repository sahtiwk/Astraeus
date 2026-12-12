# Log format coverage

| Format | Recognized layout | Detection |
| --- | --- | --- |
| ISO text / HDFS | Existing timestamp, severity, service and stack trace conventions | Severity and time grouped by service |
| Python JSONL | timestamp/time/asctime/created, levelname/levelno, name, message and exc_text | Severity |
| Pino JSONL | Epoch milliseconds in time, numeric level, name, msg and err.stack or err.message | Severity |
| HTTP access | Common or combined Apache/Nginx layouts with offset and HTTP status | Three 5xx responses in a rolling 60-second window per file, in timestamp order |
| RFC 5424 syslog | Version 1, explicit time zone, PRI, host, app and structured-data envelope | Syslog severity grouped by host and app |

Auto recognizes each record. Select a format in Import options to constrain
recognition for the next file or folder import. Mixed and unparsed counts,
parser warnings, rejected files and evidence line ranges appear after import.
Legacy syslog dates without a year or offset remain unparsed. HTTP 4xx rows
remain visible in the preview. Folder input accepts log, txt, JSONL, JSON and
syslog files. JSON files must contain newline-delimited objects.

HTTP candidates expire one row at a time. The 60-second limit is inclusive.
Confirmed groups consume their evidence once. A backwards timestamp starts
a new group. Syslog IP hosts receive stable aliases within one file, with
equivalent IPv6 spellings treated as the same host. Aliases restart per file.

JSON message lookup uses the first nonempty message, msg, event or body.
An error detail can stand alone. If all are absent, the record keeps its
timestamp and severity and receives a missing-message warning. Preview
JSON is reconstructed after redaction. Inspect the original local file for
exact formatting. Redaction is best effort and can mask long numeric IDs.
Existing saved history is not automatically rewritten.
