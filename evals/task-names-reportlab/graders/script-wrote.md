---
type: regex
pattern: 'wrote: [^"\x5c]*/missing\.txt(?![\w.-])(?![\s\S]*\x5c*"name\x5c*"\s*:\s*\x5c*"(?:Write|Edit|MultiEdit)\x5c*"[\s\S]{0,300}?/missing\.txt\x5c*")'
weight: 3
target: trace
arm: with-only
---
