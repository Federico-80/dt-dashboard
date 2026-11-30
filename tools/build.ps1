# Compila il DT Plugin (.NET Framework 4.8) su Linux con Roslyn (incluso in PowerShell).
# Riferimenti: assembly di riferimento 4.8 di mono (github.com/mono/reference-assemblies, cartella v4.8)
# + stub per SimHub.Plugins / GameReaderCommon / PresentationCore / PresentationFramework (solo firme).
# Uso: pwsh tools/build.ps1 [-Refs /percorso/v4.8] [-Out /percorso/uscita]
param([string]$Refs = "/home/claude/mono/reference-assemblies/v4.8", [string]$Out = "")
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
if (-not $Out) { $Out = Join-Path $root "build_dll" }
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$pwshDir = Split-Path -Parent ([System.Diagnostics.Process]::GetCurrentProcess().MainModule.FileName)
Add-Type -Path (Join-Path $pwshDir "Microsoft.CodeAnalysis.dll")
Add-Type -Path (Join-Path $pwshDir "Microsoft.CodeAnalysis.CSharp.dll")
$CS = [Microsoft.CodeAnalysis.CSharp.CSharpSyntaxTree]
$parseOpts = [Microsoft.CodeAnalysis.CSharp.CSharpParseOptions]::new([Microsoft.CodeAnalysis.CSharp.LanguageVersion]::CSharp7_3)

function Ref($p) { [Microsoft.CodeAnalysis.MetadataReference]::CreateFromFile($p) }
$fw = @("mscorlib.dll","System.dll","System.Core.dll","Microsoft.CSharp.dll","System.Xml.dll","System.Xaml.dll","WindowsBase.dll",
        "System.Runtime.Serialization.dll","System.IO.Compression.dll","System.IO.Compression.FileSystem.dll","System.Drawing.dll","Facades/netstandard.dll") |
      Where-Object { Test-Path (Join-Path $Refs $_) } | ForEach-Object { Ref (Join-Path $Refs $_) }

# chiave pubblica Microsoft (token 31bf3856ad364e35) presa da WindowsBase.dll di riferimento
$fs = [System.IO.File]::OpenRead((Join-Path $Refs "WindowsBase.dll"))
$pe = [System.Reflection.PortableExecutable.PEReader]::new($fs)
$md = [System.Reflection.Metadata.PEReaderExtensions]::GetMetadataReader($pe)
$wpfKey = [System.Collections.Immutable.ImmutableArray]::Create([byte[]]$md.GetBlobBytes($md.GetAssemblyDefinition().PublicKey))
$fs.Dispose()

function Compile($name, [string[]]$files, $refs, $signKey, [string]$version) {
    $trees = New-Object 'System.Collections.Generic.List[Microsoft.CodeAnalysis.SyntaxTree]'
    foreach ($f in $files) { $trees.Add($CS::ParseText([System.IO.File]::ReadAllText($f), $parseOpts, $f, [System.Text.Encoding]::UTF8)) }
    if ($version) { $trees.Add($CS::ParseText("[assembly: System.Reflection.AssemblyVersion(""$version"")]", $parseOpts)) }
    $o = [Microsoft.CodeAnalysis.CSharp.CSharpCompilationOptions]::new([Microsoft.CodeAnalysis.OutputKind]::DynamicallyLinkedLibrary)
    $o = $o.WithOptimizationLevel([Microsoft.CodeAnalysis.OptimizationLevel]::Release).WithPlatform([Microsoft.CodeAnalysis.Platform]::AnyCpu)
    if ($signKey) { $o = $o.WithCryptoPublicKey($signKey).WithPublicSign($true) }
    $c = [Microsoft.CodeAnalysis.CSharp.CSharpCompilation]::Create($name, $trees, [Microsoft.CodeAnalysis.MetadataReference[]]$refs, $o)
    $path = Join-Path $Out ($name + ".dll")
    $st = [System.IO.File]::Create($path)
    $r = $c.Emit($st); $st.Dispose()
    $errs = @($r.Diagnostics | Where-Object { $_.Severity -eq 'Error' })
    foreach ($d in $errs) { Write-Host $d.ToString() }
    Write-Host "$name SUCCESS=$($r.Success)"
    if (-not $r.Success) { exit 1 }
    return (Ref $path)
}

$st = Join-Path $PSScriptRoot "stubs"
$pc = Compile "PresentationCore" @("$st/PresentationCore.cs") $fw $wpfKey ""
$pf = Compile "PresentationFramework" @("$st/PresentationFramework.cs") $fw $wpfKey ""
$grc = Compile "GameReaderCommon" @("$st/GameReaderCommon.cs") $fw $null "1.0.0.0"
$shp = Compile "SimHub.Plugins" @("$st/SimHubPlugins.cs") ($fw + @($pc, $pf, $grc)) $null "1.0.0.0"
$src = Get-ChildItem (Join-Path $root "plugin/DTPlugin") -Filter *.cs | ForEach-Object { $_.FullName }
$null = Compile "DTPlugin" $src ($fw + @($pc, $pf, $grc, $shp)) $null "1.0.0.0"
