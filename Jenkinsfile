pipeline {
    agent any

    environment {
        BACKEND_DIR = "${WORKSPACE}\\backend"
        FRONTEND_DIR = "${WORKSPACE}\\frontend"
        VENV_PY = "${WORKSPACE}\\backend\\.venv\\Scripts\\python.exe"
        NEXT_PUBLIC_API_BASE_URL = "http://127.0.0.1:8000"
        SELENIUM_HEADLESS = "true"
        SELENIUM_BASE_URL = "http://localhost:3000"
    }

    stages {
        stage('Database Reset & Seed') {
            steps {
                bat """
                cd /d "%BACKEND_DIR%"
                "%VENV_PY%" -m alembic upgrade head
                "%VENV_PY%" scripts\\reset.py
                """
            }
        }

        stage('Backend Pytest Suite') {
            steps {
                bat """
                if not exist test-results mkdir test-results
                cd /d "%BACKEND_DIR%"
                "%VENV_PY%" -m pytest -v --ignore=tests/selenium --junitxml="%WORKSPACE%\\test-results\\pytest-backend.xml"
                """
            }
        }

        stage('Frontend Typecheck & Build') {
            steps {
                bat """
                cd /d "%FRONTEND_DIR%"
                call npx tsc --noEmit
                call npm run build
                """
            }
        }

        stage('Selenium E2E Tests') {
            steps {
                powershell '''
                $ErrorActionPreference = "Stop"
                $backendProc = Start-Process -FilePath "$env:VENV_PY" `
                    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
                    -WorkingDirectory $env:BACKEND_DIR -PassThru -WindowStyle Hidden
                $frontendProc = Start-Process -FilePath "npm.cmd" `
                    -ArgumentList "run", "start", "--", "-p", "3000" `
                    -WorkingDirectory $env:FRONTEND_DIR -PassThru -WindowStyle Hidden
                try {
                    for ($i = 0; $i -lt 30; $i++) {
                        try {
                            $h = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/v1/health" -UseBasicParsing -TimeoutSec 2
                            $f = Invoke-WebRequest -Uri "http://localhost:3000" -UseBasicParsing -TimeoutSec 2
                            if ($h.StatusCode -eq 200 -and $f.StatusCode -eq 200) { break }
                        } catch {}
                        Start-Sleep -Seconds 1
                    }
                    Push-Location $env:BACKEND_DIR
                    & $env:VENV_PY -m pytest tests/selenium -v --junitxml="$env:WORKSPACE\\test-results\\pytest-selenium.xml"
                    $code = $LASTEXITCODE
                    Pop-Location
                    if ($code -ne 0) { exit $code }
                } finally {
                    Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
                    Stop-Process -Id $frontendProc.Id -Force -ErrorAction SilentlyContinue
                }
                '''
            }
        }
    }

    post {
        always {
            junit allowEmptyResults: true, testResults: 'test-results/*.xml'
        }
    }
}
