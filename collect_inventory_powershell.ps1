param(
    [Parameter(Mandatory = $true)]
    [string]$InputDir,

    [Parameter(Mandatory = $true)]
    [string]$OutputDir
)

$ErrorActionPreference = "Stop"

function Normalize-Value {
    param([AllowNull()][object]$Value)
    if ($null -eq $Value) { return "" }
    return (($Value | Out-String).Trim() -replace "\s+", " ")
}

function Get-DocumentTypeFromName {
    param([string]$Name)
    $lower = $Name.ToLowerInvariant()
    if ($lower -match "certificado|calibra|rbc|inmetro") { return "certificado_calibracao_provavel" }
    if ($lower -match "manutenc|preventiva|corretiva|ordem.?de.?serv") { return "manutencao_provavel" }
    if ($lower -match "qualifica|\bqi\b|\bqo\b|\bqp\b|\bqd\b|requalifica") { return "qualificacao_provavel" }
    if ($lower -match "\bpop\b|procedimento|instrucao|instrução|manual") { return "pop_procedimento_provavel" }
    if ($lower -match "verifica|checagem|teste.?diario|teste.?diário") { return "verificacao_provavel" }
    if ($lower -match "contrato|cotacao|cotação|proposta|orcamento|orçamento") { return "contrato_cotacao_provavel" }
    if ($lower -match "relatorio|relatório|laudo|parecer") { return "relatorio_laudo_provavel" }
    return "nao_classificado"
}

function Get-FirstRegexMatch {
    param(
        [string]$Text,
        [string]$Pattern
    )
    $match = [regex]::Match($Text, $Pattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
    if ($match.Success) { return $match.Value.ToUpperInvariant() }
    return ""
}

function Get-MatchesJoined {
    param(
        [string]$Text,
        [string]$Pattern
    )
    $matches = [regex]::Matches($Text, $Pattern, [System.Text.RegularExpressions.RegexOptions]::IgnoreCase)
    $values = @()
    foreach ($match in $matches) {
        $values += $match.Value
    }
    return (($values | Select-Object -Unique) -join " | ")
}

$resolvedInput = Resolve-Path -LiteralPath $InputDir
if (-not (Test-Path -LiteralPath $OutputDir)) {
    New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
}
$resolvedOutput = Resolve-Path -LiteralPath $OutputDir

$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$inventoryPath = Join-Path $resolvedOutput "inventario_basico_powershell_$timestamp.csv"
$duplicatesPath = Join-Path $resolvedOutput "duplicidades_basicas_powershell_$timestamp.csv"
$summaryPath = Join-Path $resolvedOutput "resumo_basico_powershell_$timestamp.txt"

Write-Host "Inventariando arquivos..."
Write-Host "Entrada: $resolvedInput"
Write-Host "Saida:   $resolvedOutput"

$records = @(Get-ChildItem -LiteralPath $resolvedInput -Recurse -File -Force | ForEach-Object {
    $hash = ""
    try {
        $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash
    } catch {
        $hash = "ERRO_HASH: $($_.Exception.Message)"
    }

    $relativePath = $_.FullName.Substring($resolvedInput.Path.Length).TrimStart([char[]]"\/")
    $documentType = Get-DocumentTypeFromName -Name $_.Name
    $equipmentCode = Get-FirstRegexMatch -Text $_.Name -Pattern "\b(CQ[-_\s]?[A-Z]{2,12}[-_\s]?\d{1,6}|EQ[-_\s]?\d{1,6}|EQUIP[-_\s]?\d{1,6}|[A-Z]{2,10}[-_]\d{2,6})\b"
    $dates = Get-MatchesJoined -Text $_.Name -Pattern "\b(\d{2}[/-]\d{2}[/-]\d{2,4}|\d{4}[/-]\d{2}[/-]\d{2})\b"

    [PSCustomObject]@{
        caminho = $_.FullName
        caminho_relativo = $relativePath
        pasta = $_.DirectoryName
        nome_arquivo = $_.Name
        extensao = $_.Extension.ToLowerInvariant()
        tamanho_kb = [math]::Round($_.Length / 1KB, 2)
        modificado_em = $_.LastWriteTime.ToString("s")
        sha256 = $hash
        tipo_documento_por_nome = $documentType
        codigo_equipamento_por_nome = $equipmentCode
        datas_no_nome = $dates
    }
})

$records | Export-Csv -LiteralPath $inventoryPath -Delimiter ";" -NoTypeInformation -Encoding UTF8

$duplicates = @($records |
    Where-Object { $_.sha256 -and -not $_.sha256.StartsWith("ERRO_HASH") } |
    Group-Object sha256 |
    Where-Object { $_.Count -gt 1 } |
    ForEach-Object {
        $groupId = $_.Name.Substring(0, 12)
        foreach ($item in $_.Group) {
            [PSCustomObject]@{
                grupo_hash = $groupId
                sha256 = $item.sha256
                nome_arquivo = $item.nome_arquivo
                caminho = $item.caminho
                tamanho_kb = $item.tamanho_kb
            }
        }
    })

if ($duplicates.Count -gt 0) {
    $duplicates | Export-Csv -LiteralPath $duplicatesPath -Delimiter ";" -NoTypeInformation -Encoding UTF8
} else {
    "grupo_hash;sha256;nome_arquivo;caminho;tamanho_kb" | Set-Content -LiteralPath $duplicatesPath -Encoding UTF8
}

$totalSizeMb = [math]::Round((($records | Measure-Object tamanho_kb -Sum).Sum / 1024), 2)
$byExtension = $records | Group-Object extensao | Sort-Object Count -Descending | ForEach-Object { "  $($_.Name): $($_.Count)" }
$byType = $records | Group-Object tipo_documento_por_nome | Sort-Object Count -Descending | ForEach-Object { "  $($_.Name): $($_.Count)" }
$duplicateCount = ($duplicates | Measure-Object).Count

@(
    "Resumo basico PowerShell - CQ",
    "Gerado em: $(Get-Date -Format s)",
    "Entrada: $resolvedInput",
    "Total de arquivos: $($records.Count)",
    "Tamanho total aproximado MB: $totalSizeMb",
    "Arquivos duplicados por hash: $duplicateCount",
    "",
    "Por extensao:",
    $byExtension,
    "",
    "Por tipo provavel no nome:",
    $byType,
    "",
    "Arquivos gerados:",
    "  $inventoryPath",
    "  $duplicatesPath"
) | Set-Content -LiteralPath $summaryPath -Encoding UTF8

Write-Host "Concluido. Arquivos gerados:"
Write-Host "  $inventoryPath"
Write-Host "  $duplicatesPath"
Write-Host "  $summaryPath"
