# 要求

## 后续摘要详细程度（2026-12-14 用户确认）

以后按《2026第50周简报》详细版生成，执行规则见 `code/generation/detail_policy.md`。通常每篇2—3条、参考250—450字；多产品长篇汇总可按原文章节扩至4—12条，先说明整篇性质、条目数量和覆盖范围，不能用其中一个游戏代替整篇。具体说明玩法操作、触发与资源取舍，开发问题与迭代案例，或市场数据与统计口径；不以“增强体验、提升留存”等笼统概括代替细节。证据不足时标明阅读范围，不为凑字数编造内容。保留三类主题、来源与日期、原文链接、受限链接独立行和左对齐来源统计表。本条优先于下方早期模板中较简略的摘要要求。

1.采集信息来源及配置表

| 平台 | 链接 | 备注 | 需要的内容 | 账号 | 密码 | 频率 | 备注 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| GameRefinery | 链接：https://www.gamerefinery.com/blog/ | 这个里面的游戏相关内容比较多 占比比较大 只要和游戏产品设计相关的都要，还有主页像游戏市场9月回顾这类的 | 只要和游戏产品设计相关的都要，游戏市场9月回顾这类 |  |  | 本周更新上周内容 |  |
| Deconstructor of Fun | 链接：https://www.deconstructoroffun.com/blog | 有账号登录弹窗，每切换一次界面，均有弹窗登录，但是不强制登录，建议使用账号-Game Mechanic板块 | Game Mechanic板块 |  |  | 本周更新上周内容 |  |
| Sensor Tower | 链接：https://sensortower-china.com/zh-CN/blog | 暂时无登录强制-游戏相关内容比较多 占比比较大 只要和游戏产品设计相关的都要 | 只要和游戏产品设计相关的都要 |  |  | 本周更新上周内容 |  |
| gamedeveloper | 链接：https://www.gamedeveloper.com/about-the-game-developer-podcast | 可看，无登录强制-游戏相关内容比较多 占比比较大 只要和游戏产品设计相关的都要 | 只要和游戏产品设计相关的都要 |  |  | 本周更新上周内容 |  |
| Naavik | 链接：https://naavik.substack.com/hasbros-new-playbook-more-magic-fewer-big-bets | 需要账号-游戏相关内容比较多 占比比较大 只要和游戏产品设计相关的都要 | 只要和游戏产品设计相关的都要 | jessica@fexloragames.com |  | 本周更新上周内容 | 需要验证码 |
| substack | 链接：https://substack.com/ | 更新了网站链接。如果有发布游戏相关的内容就可以加进去，我看他里面应该不太多 | 游戏相关的内容 |  |  | 本周更新上周内容 |  |
| fandom/gamewiki | 链接：https://www.fandom.com/ | 是这个网站，访问内容时有认证，需要账号及机器人检测程序 | 游戏相关的内容 | jessica@fexloragames.com | ******** | 本周更新上周内容 |  |


根据路径："D:\All_thing\Uesr_code\XMPL-report_week\train_set"里面的模板格式，生成简报，
简报采集推送频率：一周一次，本周推送上一周新发布内容，在每个星期周一上午10.15分
简报的数据来源："D:\All_thing\Uesr_code\XMPL-report_week\request.md"中表格的 -1.采集信息来源及配置表
要求：
关于游戏开发领域的最新访谈、见解和新闻，最好能把这些网站的内容总结成我们自己的一份周报，方便跟上热点，另外每个小节加上对应的文章链接就好
推送形式：markdown文档
命名要求："20xx第xx周简报"
在文档内写上这一周的开始时间结束时间，例："20260105-20260111" ，表示这2026年02周的开始时间，结束时间 
其次在lark云文档链接：https://bjp1xt3vsju1.jp.larksuite.com/wiki/EPYTwPPcgi7kQGkfEVAjL1qEp5f ，另存一份简报，同样命名
markdown简报保存路径
周简报保存路径： "D:\All_thing\Uesr_code\XMPL-report_week\report_add\week"
月简报保存路径： "D:\All_thing\Uesr_code\XMPL-report_week\report_add\month"
季度简报保存路径："D:\All_thing\Uesr_code\XMPL-report_week\report_add\quar"
年简报保存路径： "D:\All_thing\Uesr_code\XMPL-report_week\report_add\year"
所有代码保存路径："D:\All_thing\Uesr_code\XMPL-report_week\code",后续所有代码在这个路径下新建文件夹保存

通过lark机器人推送markdown文档

最后把项目文件提交到Github仓库：

整个项目文件："D:\All_thing\Uesr_code\XMPL-report_week"

目标仓库：https://github.com/xmpl-luo/xmpl-report_week.git

