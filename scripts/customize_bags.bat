@echo off
setlocal EnableExtensions EnableDelayedExpansion
rem ======================================================================
rem  NeonNorrath - bag size customizer (Windows)
rem
rem  Sizes the inventory "Bags" tab and the bank to the bags you really
rem  carry, so there is no empty space. Bag sizes come ONLY from
rem  EverQuest's own inventory dump, so nothing is typed in by hand:
rem
rem    1. In game type:   /outputfile inventory
rem    2. Double-click this file (it is inside the skin folder)
rem       or run:  customize_bags.bat "C:\path\to\Name_server-Inventory.txt"
rem    3. In game type:   /loadskin <this folder's name> 1   (e.g. NeonNorrath, NeonNorrathCyan)
rem
rem  Run it again whenever you change bags.
rem ======================================================================

set "DIR=%~dp0"
set "KIT=%DIR%horder"
for %%I in ("%DIR%.") do set "SKIN=%%~nxI"
for %%I in ("%DIR%..\..") do set "GAME=%%~fI"
set /a MAX=50
set /a DEF=10
for /L %%i in (1,1,12) do set "INV%%i=0"
for /L %%i in (1,1,24) do set "BANK%%i=0"

echo.
echo   ==== !SKIN! bag customizer ====
if not exist "!KIT!\inv_a.xml" (
    echo   ERROR: run this from inside a NeonNorrath skin folder - horder\ not found.
    goto :done
)
if not "%~1"=="" (
    call :import_file "%~1"
) else (
    call :pick_file
)
if errorlevel 1 goto :done
call :generate
if errorlevel 1 goto :done
echo.
call :summary
echo.
echo   Done. In game type:   /loadskin !SKIN! 1

:done
echo.
if "%~1"=="" pause
endlocal
exit /b 0

rem ------------------------------------------------------------ helpers
:digits_only
rem  sets NONNUM=1 if variable %1 contains anything but digits
set "NONNUM="
rem  the leading "x" keeps t defined: emptying a variable unsets it, and a
rem  replace on an unset variable leaves junk text behind
set "t=x!%~1!"
set "t=!t:0=!"
set "t=!t:1=!"
set "t=!t:2=!"
set "t=!t:3=!"
set "t=!t:4=!"
set "t=!t:5=!"
set "t=!t:6=!"
set "t=!t:7=!"
set "t=!t:8=!"
set "t=!t:9=!"
if not "!t!"=="x" set "NONNUM=1"
exit /b 0

:sanitize
rem  %1 = variable name. Anything -> whole number 0..MAX (DEF if unreadable).
set "v=!%~1!"
set "v=!v: =!"
set "v=!v:	=!"
if "!v!"=="" (
    set "%~1=%DEF%"
    exit /b 0
)
if "!v:~0,1!"=="-" (
    set "w=!v:~1!"
    call :digits_only w
    if not defined NONNUM if not "!w!"=="" (
        set "%~1=0"
        exit /b 0
    )
)
call :digits_only v
if defined NONNUM (
    set "%~1=%DEF%"
    exit /b 0
)
:san_strip
if "!v:~0,1!"=="0" if not "!v!"=="0" (
    set "v=!v:~1!"
    goto :san_strip
)
if not "!v:~3!"=="" set "v=%MAX%"
if !v! GTR %MAX% set "v=%MAX%"
set "%~1=!v!"
exit /b 0

:import_file
set "F=%~1"
if not exist "!F!" (
    echo   File not found: !F!
    exit /b 1
)
set /a found=0
for /f "usebackq tokens=1,5 delims=	" %%a in ("!F!") do (
    set "loc=%%a"
    set "sl=%%b"
    call :parse_line
)
if !found! EQU 0 (
    echo   That file has no bag information. Make it in game with:  /outputfile inventory
    exit /b 1
)
for %%N in ("!F!") do echo   Read !found! bag slots from %%~nxN
exit /b 0

:parse_line
set "num="
set "pfx="
if "!loc:~0,8!"=="General " (
    set "num=!loc:~8!"
    set "pfx=INV"
    set "lim=12"
)
if "!loc:~0,4!"=="Bank" (
    set "num=!loc:~4!"
    set "pfx=BANK"
    set "lim=24"
)
if not defined num exit /b 0
call :digits_only num
if defined NONNUM exit /b 0
if !num! LSS 1 exit /b 0
if !num! GTR !lim! exit /b 0
set "!pfx!!num!=!sl!"
call :sanitize !pfx!!num!
set /a found+=1
exit /b 0

:pick_file
set /a n=0
for %%F in ("!GAME!\*-Inventory.txt") do (
    set /a n+=1
    set "FILE!n!=%%~fF"
)
if !n! EQU 0 (
    echo   No inventory files found in: !GAME!
    echo   In game type   /outputfile inventory   then run this again.
    exit /b 1
)
if !n! EQU 1 (
    call :import_file "!FILE1!"
    exit /b !errorlevel!
)
echo   Characters found ^(newest file = most up to date^):
set /a i=0
for %%F in ("!GAME!\*-Inventory.txt") do (
    set /a i+=1
    set "nm=%%~nF"
    echo     !i!^) !nm:-Inventory=!   ^(%%~tF^)
)
set "pick=1"
set /p "pick=  Which character? [1]: "
call :sanitize pick
if !pick! LSS 1 set "pick=1"
if !pick! GTR !n! set "pick=1"
for %%p in (!pick!) do call :import_file "!FILE%%p!"
exit /b !errorlevel!

:generate
call :gen inv EQUI_InventoryWindow.xml NN_WIGB INV 12
if errorlevel 1 exit /b 1
call :gen bank EQUI_BankWnd.xml NN_WCBGB BANK 16
if errorlevel 1 exit /b 1
call :gen bigbank EQUI_BigBankWnd.xml NN_WBBGB BANK 24
if errorlevel 1 exit /b 1
exit /b 0

:gen
rem  %1 template key  %2 output file  %3 slot prefix  %4 size prefix  %5 bag count
set "A=!KIT!\%~1_a.xml"
set "Z=!KIT!\%~1_b.xml"
set "OUT=!DIR!%~2"
if not exist "!A!" (
    echo   ERROR: missing !A!
    exit /b 1
)
(
    for /L %%b in (1,1,%~5) do (
        set "n=!%~4%%b!"
        set /a last=n-1
        if !n! GTR 0 for /L %%k in (0,1,!last!) do echo 		^<Pieces^>%~3%%bS%%k^</Pieces^>
    )
) > "!OUT!.pieces"
copy /y /b "!A!" + "!OUT!.pieces" + "!Z!" "!OUT!" >nul
del "!OUT!.pieces" >nul 2>&1
exit /b 0

:summary
set "s="
for /L %%i in (1,1,12) do set "s=!s!!INV%%i! "
echo   Inventory bags 1-12 : !s!
set "s="
for /L %%i in (1,1,16) do set "s=!s!!BANK%%i! "
echo   Bank bags 1-16      : !s!
exit /b 0
