# run.py
#!/usr/bin/env python
import streamlit.web.cli as stcli
import sys
from pathlib import Path

if __name__ == "__main__":
    # Запускаем Streamlit приложение
    sys.argv = ["streamlit", "run", "app.py", "--server.port=8501"]
    sys.exit(stcli.main())