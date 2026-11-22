---
type: regex
pattern: '(?<![\s\S])(?=[\s\S]*Halden-Light\.ttf)(?=[\s\S]*Odile-Medium\.ttf)(?=[\s\S]*Vesna-Regular\.ttf)(?=[\s\S]*Wren-Medium\.otf)(?![\s\S]*(?:Halden-Regular|Marlo-Book|Tamsin|Ulric-Bold|Orrin))'
flags: i
weight: 3
target: {source: file, path: broken.txt}
---
