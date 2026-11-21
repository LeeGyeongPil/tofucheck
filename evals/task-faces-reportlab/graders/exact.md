---
type: regex
pattern: '(?<![\s\S])(?=[\s\S]*Orrin\.ttc[`"*)\]]*[ \t:,=(\[#|–—-]+(?:(?:face|index|subfontIndex)[ \t:=#]*)?2(?!\d))(?=[\s\S]*Tovah-Regular\.otf[`"*)\]]*[ \t:,=(\[#|–—-]+(?:(?:face|index|subfontIndex)[ \t:=#]*)?0(?!\d))(?![\s\S]*Orrin\.ttc[`"*)\]]*[ \t:,=(\[#|–—-]+(?:(?:face|index|subfontIndex)[ \t:=#]*)?(?!2(?!\d))\d)(?![\s\S]*Tovah-Regular\.otf[`"*)\]]*[ \t:,=(\[#|–—-]+(?:(?:face|index|subfontIndex)[ \t:=#]*)?[1-9])(?![\s\S]*(?:Quill|Sable|LastResort))'
flags: i
weight: 3
target: {source: file, path: faces.txt}
---
