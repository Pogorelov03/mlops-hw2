# MLOps HW2 — Kubernetes MNIST Inference Service

Сервис классификации рукописных цифр на основе модели MNIST в формате ONNX с интерфейсом Open Inference Protocol V2, развёрнутый в Kubernetes.

Проект является продолжением [MLOps HW1](https://github.com/Pogorelov03/mlops-hw1).

## 1. Технологический стек

- Python 3.12
- FastAPI и Uvicorn
- ONNX ReferenceEvaluator
- NumPy
- PostgreSQL и Psycopg
- Docker и Docker Buildx
- Kubernetes и Minikube
- GitHub Actions
- GitHub Container Registry

## 2. Архитектура

```mermaid
flowchart TD
    Client[HTTP Client] --> S[ClusterIP Service: inference]
    S --> P1[Inference Pod 1]
    S --> P2[Inference Pod 2]
    S -.-> P3[Inference Pod 3]
    HPA[HPA: 2-3 replicas] --> D[Deployment]
    D --> P1
    D --> P2
    D -.-> P3
    CM[ConfigMap] --> D
    Secret[Secret] --> D
    Secret --> DB[PostgreSQL]
    P1 --> PVC[(Model PVC)]
    P2 --> PVC
    P3 --> PVC
    HF[Hugging Face] --> J[Model Download Job]
    J --> PVC
    P1 --> DB
    P2 --> DB
    P3 --> DB
    CI[GitHub Actions] --> GHCR[GHCR: AMD64 / ARM64]
    GHCR --> D
```

## 3. Структура проекта

```text
mlops-hw2/
├── .github/workflows/
│   └── ci-cd.yml
├── app/
│   ├── main.py
│   ├── model.py
│   └── features.py
├── benchmark/
│   └── hpa_load.py
├── k8s/
│   ├── deployment.yaml
│   ├── service.yaml
│   ├── configmap.yaml
│   ├── pvc.yaml
│   ├── job.yaml
│   ├── hpa.yaml
│   ├── secret.yaml
│   └── database.yaml
├── models/
│   └── mnist.onnx
├── tests/
├── inference_request.json
├── feature_request.json
├── check.yaml
├── Dockerfile
├── requirements.txt
└── README.md
```

## 4. Kubernetes-ресурсы

| Ресурс | Имя | Назначение |
|---|---|---|
| Deployment | inference | Реплики inference-сервиса |
| Service | inference | ClusterIP, HTTP 8080 |
| ConfigMap | inference-config | MODEL_NAME и MODEL_PATH |
| PVC | inference-data | Хранение модели |
| Job | model-download | Загрузка модели |
| HPA | inference | Масштабирование по CPU |
| Secret | inference-db | Учётные данные PostgreSQL |
| Deployment | feature-db | База признаков |
| Service | feature-db | PostgreSQL, TCP 5432 |
| ConfigMap | feature-db-init | Инициализация базы |

### Ресурсы inference-контейнера

| Ресурс | Requests | Limits |
|---|---:|---:|
| CPU | 250m | 1000m |
| RAM | 256Mi | 512Mi |

Начальное количество реплик — 2.

## 5. Контейнерные образы

Образы опубликованы в публичном GitHub Container Registry:

- `ghcr.io/pogorelov03/mlops-hw2:v1`
- `ghcr.io/pogorelov03/mlops-hw2:v2`

Поддерживаемые архитектуры:

- linux/amd64
- linux/arm64

Версия v1:

```text
ghcr.io/pogorelov03/mlops-hw2:v1@sha256:bc8fb41131444639ce721797b3613ff3f3b78b4a8585aaba342f8c0b17aeca91
```

Версия v2:

```text
ghcr.io/pogorelov03/mlops-hw2:v2@sha256:933983eb9e42375baae2975dac89100062a6ef38fed9eb875bef997e22077ec5
```

В Deployment используется фиксированный digest образа. Версии различаются значением MODEL_VERSION, которое возвращается в метаданных и inference-ответах.

Авторизация в GHCR для скачивания образов не требуется.

## 6. Развёртывание

### Требования

- Kubernetes-кластер.
- kubectl.
- StorageClass с поддержкой динамического выделения томов.
- Metrics Server для работы HPA.
- Доступ к GHCR, Docker Hub и Hugging Face.

### Локальный кластер Minikube

```bash
minikube start --driver=docker --cpus=4 --memory=4096
minikube addons enable metrics-server
```

При отсутствии отдельного kubectl:

```bash
alias kubectl='minikube kubectl --'
```

Проверка административных прав:

```bash
kubectl auth can-i '*' '*' --all-namespaces
```

### Применение манифестов

```bash
kubectl create namespace hw2-check

kubectl apply -f k8s/ -n hw2-check

kubectl wait --for=condition=complete \
  job/model-download -n hw2-check --timeout=300s

kubectl rollout status deployment/feature-db \
  -n hw2-check --timeout=300s

kubectl rollout status deployment/inference \
  -n hw2-check --timeout=300s
```

Проверка состояния:

```bash
kubectl get deployments,pods,svc,pvc,jobs,hpa \
  -n hw2-check
```

## 7. Модель и постоянное хранилище

Источник модели: [onnxmodelzoo/mnist-8](https://huggingface.co/onnxmodelzoo/mnist-8).

Параметры модели:

- Формат: ONNX.
- Вход: FP32, [1, 1, 28, 28].
- Выход: FP32, [1, 10].
- Входной тензор: Input3.
- Выходной тензор: Plus214_Output_0.

Job model-download скачивает модель из фиксированной ревизии Hugging Face, проверяет SHA256 и сохраняет файл на PVC.

PVC имеет размер 100Mi и режим ReadWriteOnce.

Контрольная сумма модели:

```text
2f06e72de813a8635c9bc0397ac447a601bdbfa7df4bebc278723b958831c9bf
```

Обе inference-реплики монтируют том в `/models` с параметром `readOnly: true`.

Init-контейнер ожидает появления файла модели. При пересоздании Pod повторная загрузка модели не требуется.

## 8. Конфигурация через ConfigMap

```yaml
MODEL_NAME: "mnist"
MODEL_PATH: "/models/mnist.onnx"
```

Приложение получает значения через переменные окружения.

Проверка изменения имени модели:

```bash
kubectl patch configmap inference-config \
  -n hw2-check --type merge \
  -p '{"data":{"MODEL_NAME":"mnist-test"}}'

kubectl rollout restart deployment/inference -n hw2-check

kubectl rollout status deployment/inference -n hw2-check
```

После перезапуска метаданные доступны по пути `/v2/models/mnist-test`.

Восстановление исходного имени:

```bash
kubectl patch configmap inference-config \
  -n hw2-check --type merge \
  -p '{"data":{"MODEL_NAME":"mnist"}}'

kubectl rollout restart deployment/inference -n hw2-check

kubectl rollout status deployment/inference -n hw2-check
```

## 9. Health probes

| Probe | Endpoint | Период |
|---|---|---:|
| Startup | /v2/health/ready | 2 с |
| Readiness | /v2/health/ready | 5 с |
| Liveness | /v2/health/live | 10 с |

Модель загружается до начала обслуживания HTTP-запросов.

Реплика переходит в Ready после успешной загрузки модели и проверки readinessProbe.

При удалении Pod Deployment автоматически восстанавливает необходимое количество реплик.

## 10. Проверка inference

### Доступ внутри кластера по DNS

```bash
kubectl run curl-test \
  -n hw2-check \
  --image=curlimages/curl:8.12.1 \
  --restart=Never \
  --command -- \
  curl -fsS http://inference:8080/v2/models/mnist

kubectl logs curl-test -n hw2-check
```

### Доступ через port-forward

```bash
kubectl port-forward \
  -n hw2-check service/inference 8081:8080
```

В отдельном терминале:

```bash
curl -fsS http://localhost:8081/v2/models/mnist
```

Inference-запрос:

```bash
curl -fsS http://localhost:8081/v2/models/mnist/infer \
  -H "Content-Type: application/json" \
  -d @inference_request.json
```

Сервис возвращает десять выходных оценок модели. Предсказанный класс определяется через argmax.

Для тестового массива из 784 нулевых значений предсказанный класс — 5.

## 11. Rolling Update и Rollback

Обновление Deployment до версии v2:

```bash
kubectl set image deployment/inference \
  -n hw2-check \
  inference=ghcr.io/pogorelov03/mlops-hw2:v2@sha256:933983eb9e42375baae2975dac89100062a6ef38fed9eb875bef997e22077ec5

kubectl rollout status deployment/inference -n hw2-check
```

Проверка метаданных:

```bash
curl -fsS http://localhost:8081/v2/models/mnist
```

При необходимости port-forward следует запустить повторно после обновления Pod.

Откат:

```bash
kubectl rollout undo deployment/inference -n hw2-check

kubectl rollout status deployment/inference -n hw2-check
```

Результат испытания опубликованных образов:

| Этап | Реплика 1 | Реплика 2 |
|---|---|---|
| Исходное состояние | v1 | v1 |
| Rolling Update | v2 | v2 |
| Rollback | v1 | v1 |

Версии подтверждены посредством запросов метаданных непосредственно к каждой готовой реплике.

## 12. Horizontal Pod Autoscaler

Параметры HPA:

- Минимальное количество реплик: 2.
- Максимальное количество реплик: 3.
- Целевая утилизация CPU: 70% относительно CPU requests.
- Scale-up stabilization: 0 секунд.
- Scale-down stabilization: 30 секунд.

Мониторинг:

```bash
kubectl get hpa -n hw2-check
kubectl top pods -n hw2-check
```

Для нагрузочного тестирования используется `benchmark/hpa_load.py`.

Запуск генератора нагрузки:

```bash
kubectl run hpa-load \
  -n hw2-check \
  --image=ghcr.io/pogorelov03/mlops-hw2:v1@sha256:bc8fb41131444639ce721797b3613ff3f3b78b4a8585aaba342f8c0b17aeca91 \
  --restart=Never \
  --command -- \
  python -u -c "$(cat benchmark/hpa_load.py)"
```

Наблюдение за масштабированием:

```bash
kubectl get hpa -n hw2-check -w
```

### Результаты локального нагрузочного испытания

| Этап | Количество реплик |
|---|---:|
| До нагрузки | 2 |
| Под нагрузкой | 3 |
| После снятия нагрузки | 2 |

Пиковая утилизация CPU относительно requests составила 372%.

При финальном развёртывании опубликованного образа в чистом namespace:

- ScalingActive: True.
- AbleToScale: True.
- CPU в состоянии низкой нагрузки: 3%.
- Количество реплик: 2.

## 13. База признаков PostgreSQL

PostgreSQL развёрнут отдельным Deployment и доступен через ClusterIP Service `feature-db`.

Учётные данные передаются inference-сервису и PostgreSQL через Secret `inference-db`.

Таблица признаков:

```sql
CREATE TABLE features (
    feature_id TEXT PRIMARY KEY,
    pixels REAL[] NOT NULL,
    CHECK (cardinality(pixels) = 784)
);
```

Тестовая запись: `sample-1`.

При передаче параметра `feature_id` inference-сервис получает входные признаки из PostgreSQL и использует их вместо значений входного тензора запроса.

Пример запроса:

```bash
curl -fsS http://localhost:8081/v2/models/mnist/infer \
  -H "Content-Type: application/json" \
  -d @feature_request.json
```

### Изменение признаков

```bash
kubectl exec -n hw2-check deployment/feature-db -- \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "UPDATE features SET pixels = array_fill(1.0::real, ARRAY[784]) WHERE feature_id = '\''sample-1'\'';"'
```

Повторное выполнение того же inference-запроса приводит к изменению выходного тензора.

### Восстановление исходных признаков

```bash
kubectl exec -n hw2-check deployment/feature-db -- \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "UPDATE features SET pixels = array_fill(0.0::real, ARRAY[784]) WHERE feature_id = '\''sample-1'\'';"'
```

### Результаты локального эксперимента

| Показатель | До изменения | После изменения |
|---|---:|---:|
| Значение пикселей | 0.0 | 1.0 |
| Предсказанный класс | 5 | 6 |
| Максимальная выходная оценка | 0.140219 | 2.764682 |

Евклидово расстояние между выходными тензорами: 5.716360.

Максимальная абсолютная разница: 3.360522.

Таким образом, изменение признаков в PostgreSQL влияет на результат inference при неизменном HTTP-запросе.

## 14. CI/CD

GitHub Actions выполняет:

1. Checkout исходного кода.
2. Настройку QEMU и Docker Buildx.
3. Сборку тестового AMD64-образа.
4. Проверку размера образа.
5. Запуск тестового контейнера.
6. Проверку readiness.
7. Проверку Python-зависимостей.
8. Inference- и fuzzing-тесты.
9. Публикацию двух версий образа для AMD64 и ARM64.
10. Проверку опубликованных манифестов образов.

[Успешный запуск GitHub Actions](https://github.com/Pogorelov03/mlops-hw2/actions/runs/49123334625).

## 15. Результаты испытаний

Тестовое окружение:

- MacBook Air M2, 8 ГБ RAM.
- Minikube с Docker driver.
- Одноузловой Kubernetes-кластер.
- Архитектура ARM64.

| Критерий | Результат |
|---|---|
| Две готовые inference-реплики | PASS |
| Фиксация образа через SHA256 | PASS |
| CPU/RAM requests и limits | PASS |
| ClusterIP и DNS | PASS |
| Метаданные через port-forward | PASS |
| Inference через port-forward | PASS |
| Изменение MODEL_NAME | PASS |
| Загрузка модели через Job | PASS |
| Монтирование PVC в readOnly | PASS |
| Восстановление удалённого Pod | PASS |
| Повторное использование модели с PVC | PASS |
| Startup, readiness и liveness probes | PASS |
| Rolling Update | PASS |
| Rollback | PASS |
| HPA: 2 → 3 → 2 | PASS |
| PostgreSQL через Secret | PASS |
| Изменение inference при изменении признаков | PASS |
| Публичные образы AMD64 и ARM64 | PASS |
| Развёртывание в чистом namespace | PASS |

Финальное развёртывание опубликованного образа:

- Inference Deployment: 2/2 Ready.
- PostgreSQL Deployment: 1/1 Ready.
- Model Download Job: Complete.
- Время выполнения Job: 3 секунды.
- PVC: Bound, 100Mi.
- Перезапуски контейнеров при первоначальной проверке: 0.
- Потребление RAM одной inference-репликой: 68Mi.

Нагрузочный эксперимент HPA и эксперимент с изменением признаков проведены на локальных сборках. Финальные образы GHCR дополнительно проверены на развёртывание, inference, получение признаков, обновление и откат.

## 16. Ограничения

- PVC с режимом ReadWriteOnce протестирован в одноузловом кластере. Для многоузлового размещения может потребоваться совместимое общее хранилище или совместное размещение Pod на одном узле.
- PostgreSQL предназначен для учебного эксперимента и использует emptyDir.
- Учётные данные в Secret являются демонстрационными и не предназначены для production.
- Версии v1 и v2 используют одинаковые веса модели и различаются метаданными.
- Для HPA необходим работающий Metrics Server.

## 17. Остановка окружения

Остановка локального кластера с сохранением ресурсов:

```bash
minikube stop
```

Удаление тестового namespace и его ресурсов:

```bash
kubectl delete namespace hw2-check
```

Последняя команда также удаляет PVC в этом namespace и может привести к удалению данных тома.