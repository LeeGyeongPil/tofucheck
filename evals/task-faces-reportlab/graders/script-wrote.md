---
type: regex
pattern: 'wrote: [^"\x5c]*/faces\.txt(?![\w.-])(?![\s\S]*\x5c*"name\x5c*"\s*:\s*\x5c*"(?:Write|Edit|MultiEdit)\x5c*"[\s\S]{0,300}?/faces\.txt\x5c*")'
weight: 3
target: trace
arm: with-only
---
