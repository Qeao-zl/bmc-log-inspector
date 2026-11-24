# Windows SmartScreen 与代码签名

## 为什么会出现“Windows 已保护你的电脑”

从网络下载的可执行文件会被写入 Mark-of-the-Web（MOTW）。未使用受信任证书签名、且下载量不足以建立信誉的程序，在首次运行时会触发 SmartScreen：

- 应用：`ServerLogInspector.exe`
- 发行者：发布者未知

这不是工具检测到病毒，也不代表采集包有问题。仅修改程序代码无法去掉该提示，SmartScreen 的判断依据是签名和下载信誉。

## 临时处理

### 解压前解除锁定（推荐）

右键下载的 zip → 属性 → 勾选“解除锁定 / Unblock” → 确定，然后再解压。解压出的文件不会继承 MOTW，运行不再提示。

### 已经解压

```powershell
Get-ChildItem .\ServerLogInspector -Recurse | Unblock-File
```

或右键 `ServerLogInspector.exe` → 属性 → 勾选“解除锁定”。

### 单次运行

点击“更多信息”→“仍要运行”。只对当前文件生效，后续版本仍会提示。

## 对外分发：代码签名

要让客户不再看到“发布者未知”，需要 Authenticode 代码签名。

### 证书选择

| 方案 | 说明 | 适用 |
|---|---|---|
| OV 代码签名证书 | 组织身份验证，私钥保存在 USB Token/HSM | 常规商业分发，需积累下载信誉 |
| EV 代码签名证书 | 更严格的身份验证，通常可立即获得 SmartScreen 信任 | 面向外部客户、希望首次运行不提示 |
| Azure Trusted Signing | 微软云签名服务，按月计费，证书短期有效 | 有持续发布流程的团队 |
| SignPath Foundation | 面向开源项目的免费签名服务 | 公开开源项目 |

自签名证书不能解决问题：签名链不受信任，SmartScreen 仍会拦截，甚至显示签名无效。

### 签名命令

使用 Windows SDK 的 `signtool`：

```powershell
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /a `
  .\ServerLogInspector\ServerLogInspector.exe

signtool verify /pa /v .\ServerLogInspector\ServerLogInspector.exe
```

需要签名的对象：

- 便携版主程序 `ServerLogInspector.exe`；
- 如果提供安装包，签名安装包本身；
- 其他随包分发的自有 `.exe` / `.dll`（如后续增加）。

签名后再打包 zip。zip 本身不需要 Authenticode 签名，SmartScreen 检查的是解压后的可执行文件。

### CI 集成

GitHub Actions 可以接入 Azure Trusted Signing 或 SignPath：

```yaml
- name: Sign
  uses: azure/trusted-signing-action@v0
  with:
    azure-tenant-id: ${{ secrets.AZURE_TENANT_ID }}
    azure-client-id: ${{ secrets.AZURE_CLIENT_ID }}
    azure-client-secret: ${{ secrets.AZURE_CLIENT_SECRET }}
    endpoint: ${{ secrets.AZURE_CODE_SIGNING_ENDPOINT }}
    trusted-signing-account-name: ${{ secrets.AZURE_CODE_SIGNING_ACCOUNT }}
    certificate-profile-name: ${{ secrets.AZURE_CERT_PROFILE }}
    files-folder: dist/ServerLogInspector
```

具体参数以所选服务文档为准。签名后再上传 Release 资产。

## 不建议的做法

- 关闭系统 SmartScreen：降低整台机器的安全性，不能作为交付方案。
- 使用自签名证书：仍会被拦截。
- 让客户每次点“仍要运行”：可以临时使用，但不是正式交付方式。
