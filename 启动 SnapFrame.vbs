' SnapFrame 启动器（无控制台窗口）
' 作用一：由脚本宿主启动，绕开资源管理器双击 .exe 时的 SmartScreen 声誉拦截
' 作用二：把当前目录固定为程序目录，保证单文件 exe 的解压缓存 SnapFrame_runtime 落在可写位置
Dim fso, sh, base
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
base = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = base
sh.Run """" & base & "\SnapFrame.exe""", 1, False