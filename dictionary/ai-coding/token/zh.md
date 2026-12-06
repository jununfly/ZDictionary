---
sense: ai-coding/token
lang: zh
word: 词元
status: ready
see_also: [ai-coding/context-window, ai-coding/input-tokens, ai-coding/model, ai-coding/next-token-prediction, ai-coding/output-tokens, ai-coding/training]
---

# 词元

模型真正读写的单位——比词小，但也不是字符。文本在进入模型前先由分词器切成
词元序列，所以「上下文窗口」、一次请求的价格与速度，都是按词元计量，而不是按
词数或字节。

不常见的字符串——标识符、哈希、base64——会比看上去拆出多得多的词元，这正是
一个小文件却异常昂贵的原因。

**Avoid:** 把「词元」当成「单词」。二者边界不对应，计费与延迟都按词元算，用词
数估会误导你。

**Usage:**

"这么一小段 JSON 怎么这么贵？"

"它的字段名很少见，被分词器切碎了很多——数词元，别数词。"
