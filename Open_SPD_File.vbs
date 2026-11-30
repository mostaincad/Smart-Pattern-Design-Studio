Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\Mostain\SmartPatternDesignStudio"
If WScript.Arguments.Count > 0 Then
    WshShell.Run """C:\Users\Mostain\SmartPatternDesignStudio\Open_SPD_DoubleClick.bat"" """ & WScript.Arguments(0) & """", 0, False
Else
    WshShell.Run """C:\Users\Mostain\SmartPatternDesignStudio\Open_SPD_DoubleClick.bat""", 0, False
End If
