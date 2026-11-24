# SignPath 申请与对接

状态：未提交，等待申请联系人及 SignPath 审核；未配置签名凭据，当前发布包未签名。

申请地址：https://signpath.org/apply

申请资料：
- Project: bmc-log-inspector
- Repository: https://github.com/Qeao-zl/bmc-log-inspector
- Downloads: https://github.com/Qeao-zl/bmc-log-inspector/releases
- License: MIT
- Maintainer / signing approver: Qeao-zl
- Description: Offline Windows desktop application for inspecting BMC server log archives. It identifies hardware warnings and failures and exports inspection reports. It does not connect to servers, upload customer logs, scan networks, or execute commands contained in logs. Built with Python and Tkinter; portable Windows binaries are produced using PyInstaller and verified by automated GUI smoke tests.
- Contact name/email: supplied privately by the maintainer; do not commit to this file.

审核通过后：
1. 在 SignPath 配置对应仓库及构建来源验证。只签自有 ServerLogInspector.exe，不重签第三方 Python/Tcl/Tk DLL。
2. 设置产物配置以匹配 upload-artifact 中的 ServerLogInspector 目录；ProductName 为 bmc-log-inspector，产品版本与发布版本一致。
3. 在 GitHub 设置 SIGNPATH_API_TOKEN secret。不要粘贴令牌到聊天或源码。
4. 设置仓库变量 SIGNPATH_ORGANIZATION_ID、SIGNPATH_PROJECT_SLUG、SIGNPATH_SIGNING_POLICY_SLUG、SIGNPATH_ARTIFACT_CONFIGURATION_SLUG；审核与来源验证配置完成后将 SIGNPATH_ENABLED 设为 true。
5. 手动运行 Sign portable build，仅 main 可运行。审批签名后下载 signed-portable 产物。工作流会检查 Authenticode、重新打包、重新计算SHA256，并启动签名后的EXE自检。
6. 获批后按实际服务状态更新README署名说明。未经批准不得声称已获得免费签名。

官方参考：https://signpath.org/terms 、https://github.com/SignPath/github-action-submit-signing-request
