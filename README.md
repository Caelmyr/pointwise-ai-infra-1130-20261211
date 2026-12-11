# DuoMark 滚筒印标对位工作台

DuoMark 把分片的模板、相机槽位读数编成一张物理相位带。扫描库把带交给独立印台，印台按当前位置实际发相对步数，保存执行后的验标回执。工作台使用 Python 3.11 标准库。

## 本地运行

```sh
export PYTHONPATH=src
python3 -m duomark --db workbench.sqlite3 demo classroom
python3 -m duomark --db workbench.sqlite3 bench 3
python3 -m unittest discover -s tests -v
```

JSON 参数可直接使用 JSON，也可用 `@文件` 读取文件或 `-` 读取标准输入。`demo` 通过独立临时印台领取带；手工操作时可使用自己的两座库。

```sh
python3 -m duomark --db workbench.sqlite3 export classroom > tape.json
python3 -m duomark --db field.sqlite3 mount sleeve @tape.json
python3 -m duomark --db field.sqlite3 start press sleeve 0 0 1
python3 -m duomark --db field.sqlite3 align press order-a
python3 -m duomark --db field.sqlite3 gate press order-a
```

HTTP 通过同一印台库读取和提交工单。

```sh
python3 -m duomark --db field.sqlite3 serve --host 127.0.0.1 --port 8080
curl http://127.0.0.1:8080/healthz
curl http://127.0.0.1:8080/station/press
```

字段与试车命令见 [接口规范](docs/SPEC.md)，数据布局见 [工程设计](docs/DESIGN.md)，修复复查见 [回归与操作手册](docs/RUNBOOK.md)。

## 可选 Docker Compose

```sh
docker compose up --build
```

服务监听宿主机 23100，SQLite 存在 `/data` 目录的卷中。
