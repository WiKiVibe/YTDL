' Starts YTDL with the bundled Python, without a console window.
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

appDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = appDir & "\python\pythonw.exe"
entry = appDir & "\main.py"

If Not fso.FileExists(pythonw) Or Not fso.FileExists(entry) Then
  MsgBox "YTDL files are missing. Please unzip the whole package again." & vbCrLf & vbCrLf & appDir, 16, "YTDL"
  WScript.Quit 1
End If

If fso.FileExists(appDir & "\runtime\flet\flet.exe") Then
  shell.Environment("PROCESS")("FLET_VIEW_PATH") = appDir & "\runtime\flet"
End If

shell.CurrentDirectory = appDir
shell.Run Chr(34) & pythonw & Chr(34) & " " & Chr(34) & entry & Chr(34), 0, False
