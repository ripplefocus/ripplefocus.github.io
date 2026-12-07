# 发新版时怎么更新官网

以前每次发版都把全站的旧版本号整体换成新版本号。这样会把「某功能从哪一版开始有」「哪一版测过」「按哪一版核对」这类写法一起改掉，FAQ 里最新那条版本说明也会被改成新版本号，上一版的说明就没了。现在改用 `_tools/release_site.py`，只动表示「最新版」的地方，并给新版本单独加一条说明。

## 规则

- 表示最新版的地方（下载按钮、页首版本行、「最新版是」、softwareVersion、llms 里的当前版本、「用涟漪安卓 vX 设……」这类用法）跟着新版走。这些位置记在 `_tools/latest_spots.json` 里，按文件和版本号前后的文字定位。
- 写明功能从哪一版开始有、哪一版改了什么、哪一版测过、按哪一版核对的地方，写当时那一版，发版时不动。新写这类句子时直接写那一版的版本号，例如「安卓 v0.1.24 起」「v0.1.21 只在模拟器上测过」。
- FAQ 的「安卓 vX 改了什么？」、llms.txt 的问答、llms-full.txt 的「New in Android vX」是版本历史，旧条目保留，新版本加在最前面。
- 不能确定是哪一版加的功能，就不写版本号。

## 步骤

1. 准备说明文件 `notes-0.1.NN.json`，内容只写这一版上了什么，和 GitHub Release 说明一致，不写测试，不用破折号，不用英文直双引号：

   ```json
   {
     "zh": "FAQ 回答正文，不含开头的发布日期和结尾的升级说明。",
     "en": "FAQ answer body in English, same scope.",
     "zh_home": "首页「最新版」一行，一句话。",
     "en_home": "One line for the home page.",
     "llms_full": "one line for llms-full.txt, lower case start."
   }
   ```

2. 在官网仓库根目录先试跑，看会改哪些文件、有没有没归类的旧版本号：

   ```bash
   python3 _tools/release_site.py --version 0.1.NN --code CODE --date YYYY-MM-DD \
     --notes notes-0.1.NN.json --release-json rel-0.1.NN.json \
     --apk ripple-v0.1.NN.apk --sha SHA256 --dry-run
   ```

   `--date` 用北京时间的发布日期。`rel-0.1.NN.json` 是 GitHub API 返回的这一版 Release 信息。

3. 看输出最后的「left unchanged」列表。这些是新写的、还没归类的旧版本号：
   - 意思是「最新版」的：加 `--accept-new` 重跑，句子里没有「加了、起、测过、核对、added、since、tested」这类词的会被当成最新版，并记进 `latest_spots.json`；剩下的手动改。
   - 意思是「从哪一版开始」的：保持不动。
4. 去掉 `--dry-run` 正式跑。脚本会复制 APK 到 `dl/`，更新 `version.json`、最新版位置、大小和 SHA-256、相关日期，并加上新版本的 FAQ、llms.txt、llms-full.txt 条目和首页「最新版」一行。
5. 跑 `python3 _tools/update_dates.py`，再跑 `python3 _tools/check_site.py`，要 0 个问题。
6. 确认仓库本地 git 邮箱是 `14247548+tumingke0@users.noreply.github.com`，提交，推到 main。等 Pages 部署完，用 curl 看一下 FAQ、llms.txt 和首页。

## 位置列表坏了怎么办

页面改版后，记录的前后文字可能对不上，这些位置会出现在「left unchanged」列表里。逐条确认后用 `--accept-new` 或手动改。如果确认全站当前版本号都已经写对，可以运行 `python3 _tools/release_site.py --init-spots` 按当前内容重建列表，它会把除版本历史以外的所有当前版本号都记成最新版，所以只能在核对过之后用。
