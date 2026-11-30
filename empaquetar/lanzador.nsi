; "Renombrar Bluetooth.exe": abre la app con el Python que va junto a el, sin consola.
; Lo compila construir_windows.sh:  makensis -DVERSION=x.y.z -DSALIDA=... lanzador.nsi
Unicode true
SetCompressor /SOLID lzma
Name "Renombrar Bluetooth"
OutFile "${SALIDA}"
Icon "..\img\icono.ico"
SilentInstall silent
RequestExecutionLevel user
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Renombrar Bluetooth"
VIAddVersionKey "FileDescription" "Renombrar Bluetooth"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "MIT - cracellch"

Section
  SetOutPath "$EXEDIR"
  IfFileExists "$EXEDIR\python\pythonw.exe" +3
    MessageBox MB_ICONSTOP "Falta la carpeta python junto a este programa. Vuelve a instalar Renombrar Bluetooth."
    Quit
  ; -E ignora PYTHONPATH/PYTHONHOME del sistema y -s los paquetes del usuario
  Exec '"$EXEDIR\python\pythonw.exe" -E -s "$EXEDIR\app\renombrar_bluetooth.py"'
SectionEnd
