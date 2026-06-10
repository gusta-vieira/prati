# Diagnóstico documental de equipamentos do CQ

Ferramenta em Python para varrer uma pasta de documentos de Controle de Qualidade, extrair informações principais e gerar um diagnóstico orientado a inventário, equipamentos, duplicidades e pendências.

## O que a ferramenta gera

Ao executar o scanner, o diretório de saída recebe:

- `01_inventario_arquivos.csv`: inventário completo dos arquivos analisados.
- `02_documentos_classificados.csv`: documentos com tipo provável, confiança, motivos e campos extraídos.
- `03_equipamentos_identificados.csv`: consolidação por equipamento/código/série/termo encontrado.
- `04_pendencias.csv`: pendências automáticas com risco e ação sugerida.
- `05_duplicidades.csv`: arquivos duplicados exatos, detectados por hash SHA-256.
- `06_arquivos_sem_texto.csv`: arquivos que não tiveram texto extraído.
- `07_resumo_gerencial.html`: painel HTML simples para leitura rápida.
- `inventario_completo.json`, `pendencias.json` e `resumo.json`: versões JSON para integrações futuras.


## Como baixar/copiar estes arquivos para o Windows?

Você precisa manter a estrutura de pastas do projeto. Não copie apenas o `.bat`, porque ele depende da pasta `cq_document_scanner` e dos arquivos auxiliares.

### Opção recomendada: levar um ZIP pronto

Se você recebeu o pacote `cq_document_scanner_windows.zip`:

1. Copie o ZIP para o computador corporativo.
2. Extraia em uma pasta local sua, por exemplo:
   `C:\Users\SEU_USUARIO\Documents\cq_document_scanner_windows`
3. Confirme que a pasta extraída contém estes itens:

```text
cq_document_scanner_windows\
├── README.md
├── run_scanner_windows.bat
├── collect_inventory_powershell.ps1
├── requirements.txt
├── requirements-ocr.txt
└── cq_document_scanner\
    ├── __init__.py
    └── scanner.py
```

4. Rode `run_scanner_windows.bat` a partir dessa pasta.
5. Use como pasta de entrada a pasta de rede onde estão os documentos, por exemplo `Z:\CQ\Equipamentos`.
6. Use como pasta de saída uma pasta local, por exemplo `%USERPROFILE%\Documents\saida_cq`.

### Se você estiver no repositório e quiser gerar o ZIP

Em um computador com Python disponível, rode:

```bash
python package_scanner.py
```

Isso gera `cq_document_scanner_windows.zip` com os arquivos necessários para copiar para o Windows.

### Se for copiar manualmente

Copie estes arquivos e pastas para uma mesma pasta local no Windows:

- `README.md`
- `run_scanner_windows.bat`
- `collect_inventory_powershell.ps1`
- `requirements.txt`
- `requirements-ocr.txt`
- pasta `cq_document_scanner`, contendo `__init__.py` e `scanner.py`

Não é necessário copiar a pasta `tests` para usar a ferramenta.

## Vou conseguir rodar no Windows 11 corporativo?

Sim, desde que o computador tenha Python 3 instalado ou liberado pelo TI. A execução básica não precisa de permissão de administrador se você usar um ambiente virtual na sua pasta de usuário.

O modo básico lê nomes de arquivos, metadados, arquivos `.txt`/`.csv`/`.log`/`.md`, PDFs com texto pesquisável, documentos `.docx` e planilhas `.xlsx`. OCR para documentos escaneados é opcional e pode exigir instalação adicional do Tesseract pelo TI.

## Instalação no Windows 11

Abra o **Prompt de Comando** ou **PowerShell** na pasta do projeto e rode:

```bat
py -3 -m venv .venv
.venv\Scripts\activate
py -3 -m pip install -r requirements.txt
```

Se o comando `py` não existir, tente `python` no lugar:

```bat
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Se a política corporativa bloquear instalação de pacotes, peça ao TI para liberar/instalar as dependências de `requirements.txt` ou para disponibilizar um ambiente Python com `pypdf`, `python-docx` e `openpyxl`.

## Uso no Windows 11

### Opção 1: launcher interativo

Depois que o Python e as dependências básicas estiverem instalados, sim: você pode rodar `run_scanner_windows.bat`. O arquivo `.bat` precisa permanecer na mesma pasta do projeto, junto com a pasta `cq_document_scanner`.

Você pode dar duplo clique em `run_scanner_windows.bat`; ele vai perguntar a pasta de entrada e usar `%USERPROFILE%\Documents\saida_cq` como saída padrão. Se preferir, execute no Prompt:

```bat
run_scanner_windows.bat "Z:\CQ\Equipamentos" "%USERPROFILE%\Documents\saida_cq"
```

O launcher verifica se a pasta de entrada existe, cria a pasta de saída se necessário, procura `.venv\Scripts\python.exe`, `py -3` ou `python`, e avisa se faltarem dependências básicas.

### Opção 2: comando Python direto

```bat
py -3 -m cq_document_scanner.scanner "Z:\CQ\Equipamentos" --saida "%USERPROFILE%\Documents\inventario_cq"
```

Também funciona com caminho UNC de rede, desde que você tenha acesso à pasta:

```bat
py -3 -m cq_document_scanner.scanner "\\servidor\rede\CQ\Equipamentos" --saida "%USERPROFILE%\Documents\inventario_cq"
```

Para incluir qualquer extensão no inventário:

```bat
py -3 -m cq_document_scanner.scanner "Z:\CQ\Equipamentos" --saida "%USERPROFILE%\Documents\inventario_cq" --incluir-todos
```


## E se não tiver Python ou liberação do TI?

Nesse caso, há três caminhos:

1. **Melhor opção:** pedir ao TI para instalar/liberar Python 3 e as dependências de `requirements.txt`. Isso permite usar o scanner completo, com leitura de PDF pesquisável, Word e Excel.
2. **Plano B sem Python:** usar o inventário básico em PowerShell. Ele não extrai texto do conteúdo de PDF/Word/Excel, mas gera uma primeira visão com lista de arquivos, tamanho, modificação, hash SHA-256, duplicidades exatas, datas no nome, código provável de equipamento no nome e tipo provável pelo nome do arquivo.
3. **Rodar em outro computador liberado:** apontando para a mesma pasta de rede, se a política interna permitir.

O próprio `run_scanner_windows.bat` oferece o Plano B quando não encontra Python ou quando faltam as dependências básicas. Se quiser rodar o plano B diretamente, use:

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File collect_inventory_powershell.ps1 -InputDir "Z:\CQ\Equipamentos" -OutputDir "%USERPROFILE%\Documents\saida_cq"
```

Arquivos gerados pelo plano B:

- `inventario_basico_powershell_*.csv`
- `duplicidades_basicas_powershell_*.csv`
- `resumo_basico_powershell_*.txt`

Esse plano B é útil para começar a organizar os ~900 arquivos, mas é mais limitado que o scanner Python.

## OCR opcional

Para OCR, instale as dependências Python extras:

```bat
py -3 -m pip install -r requirements-ocr.txt
```

Além disso, o binário do Tesseract precisa estar instalado no Windows e disponível no `PATH`. Em computador corporativo, isso normalmente depende do TI. Depois disso, rode com `--ocr`:

```bat
py -3 -m cq_document_scanner.scanner "Z:\CQ\Equipamentos" --saida "%USERPROFILE%\Documents\inventario_cq" --ocr
```

## Campos extraídos

A ferramenta tenta identificar:

- código de equipamento;
- tipo provável do documento;
- confiança e palavras que justificaram a classificação;
- número de série;
- modelo;
- fabricante/fornecedor;
- número documental;
- revisão;
- datas encontradas;
- datas em contexto de execução/emissão;
- datas em contexto de vencimento/validade;
- status potencial do resultado, como aprovado/conforme ou reprovado/não conforme;
- duplicidades exatas;
- arquivos sem texto extraível;
- documentos possivelmente obsoletos.

## Observações de uso em ambiente regulado

A classificação é heurística e deve ser usada como apoio à triagem. Antes de decisões formais sobre calibração, qualificação, manutenção, uso de equipamento ou descarte documental, valide manualmente os documentos aplicáveis e siga os procedimentos internos da empresa.
