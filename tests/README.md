# 测试眸点

在 Windows 上安装项目依赖后，从仓库根目录运行以下命令。自定义安装目录时，请相应调整解释器路径。

```powershell
& 'D:\LenovoSoftstore\Install\GazePilot\runtime\Scripts\python.exe' -m unittest discover -s tests -v
```

测试覆盖摄像头启动与释放、九点校准、停留计时、鼠标接管和窗口关闭确认。使用模拟输入，不调用真实摄像头或向其他应用发送单击。

实际指向精度需在目标设备上进行个人校准后验证。
