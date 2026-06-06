# HTTP服务模块

<cite>
**本文档引用的文件**
- [src/server/api.py](file://src/server/api.py)
- [main.py](file://main.py)
- [src/browser/query.py](file://src/browser/query.py)
- [src/captcha/slider.py](file://src/captcha/slider.py)
- [files/config.json](file://files/config.json)
- [test_api.py](file://test_api.py)
- [requirements.txt](file://requirements.txt)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构概览](#架构概览)
5. [详细组件分析](#详细组件分析)
6. [依赖关系分析](#依赖关系分析)
7. [性能考虑](#性能考虑)
8. [故障排除指南](#故障排除指南)
9. [结论](#结论)

## 简介

HTTP服务模块是特种设备证书检查器项目的核心组件，提供RESTful API接口来处理从业资格证书查询请求。该模块基于Python标准库的HTTP服务器实现，支持多线程并发处理，能够同时处理多个查询请求。模块集成了完整的证书查询流程，包括浏览器自动化、验证码识别和滑块拖动等功能。

## 项目结构

项目采用模块化设计，主要包含以下核心目录和文件：

```mermaid
graph TB
subgraph "项目根目录"
A[main.py<br/>主入口模块]
B[requirements.txt<br/>依赖包配置]
C[files/config.json<br/>配置文件]
D[logs/<br/>日志目录]
end
subgraph "源代码模块"
E[src/server/api.py<br/>HTTP服务模块]
F[src/browser/query.py<br/>浏览器查询模块]
G[src/captcha/slider.py<br/>验证码处理模块]
H[src/browser/driver.py<br/>浏览器驱动模块]
end
subgraph "测试工具"
I[test_api.py<br/>API测试脚本]
end
A --> E
A --> F
A --> G
E --> F
E --> G
F --> H
```

**图表来源**
- [main.py:1-50](file://main.py#L1-L50)
- [src/server/api.py:1-30](file://src/server/api.py#L1-L30)

**章节来源**
- [main.py:1-50](file://main.py#L1-L50)
- [requirements.txt:1-5](file://requirements.txt#L1-L5)

## 核心组件

HTTP服务模块包含以下核心组件：

### 1. QueryHandler类
继承自BaseHTTPRequestHandler，负责处理HTTP请求和响应。支持两个主要接口：
- POST /query：证书查询接口
- GET /health：健康检查接口

### 2. ThreadingHTTPServer类
基于ThreadingMixIn的多线程HTTP服务器，每个请求在独立线程中处理，避免单个慢请求阻塞其他请求。

### 3. 服务器创建和启动函数
提供便捷的服务器创建和启动接口，支持自定义端口和查询函数注入。

**章节来源**
- [src/server/api.py:20-156](file://src/server/api.py#L20-L156)

## 架构概览

系统采用分层架构设计，从上到下分为API层、业务逻辑层和底层服务层：

```mermaid
graph TB
subgraph "客户端层"
A[curl命令]
B[Python requests]
C[JavaScript fetch]
D[其他HTTP客户端]
end
subgraph "API层"
E[QueryHandler<br/>HTTP请求处理器]
F[ThreadingHTTPServer<br/>多线程服务器]
end
subgraph "业务逻辑层"
G[handle_cert_query<br/>证书查询处理]
H[perform_query<br/>查询流程执行]
end
subgraph "底层服务层"
I[Selenium WebDriver<br/>浏览器自动化]
J[Captcha识别<br/>验证码处理]
K[目标网站<br/>证书查询平台]
end
A --> E
B --> E
C --> E
D --> E
E --> F
F --> G
G --> H
H --> I
H --> J
I --> K
J --> K
```

**图表来源**
- [src/server/api.py:120-156](file://src/server/api.py#L120-L156)
- [main.py:117-268](file://main.py#L117-L268)

## 详细组件分析

### HTTP请求处理器 (QueryHandler)

QueryHandler类实现了完整的HTTP请求处理逻辑，支持两种主要的RESTful接口：

#### POST /query 接口

**请求格式：**
```json
{
    "cert_number": "620524199903142558"
}
```

**响应结构：**
- 成功响应：`{"success": true, "cert_number": "证号", "message": "查询成功", "data": {"expiry_date": "到期日期"}}`
- 失败响应：`{"success": false, "cert_number": "证号", "message": "错误信息", "data": null}`

**状态码定义：**
- 200: 查询成功
- 400: 请求参数错误或请求体格式错误
- 404: 路径不存在
- 500: 服务器内部错误

#### GET /health 接口

**响应格式：**
```json
{"status": "ok"}
```

**状态码：**
- 200: 健康检查成功

```mermaid
sequenceDiagram
participant Client as "客户端"
participant Handler as "QueryHandler"
participant Logger as "日志系统"
participant QueryFunc as "查询函数"
Client->>Handler : POST /query
Handler->>Logger : 记录请求信息
Handler->>Handler : 解析JSON请求体
Handler->>Handler : 验证cert_number参数
alt 参数验证失败
Handler->>Client : 400 Bad Request
else 参数验证成功
Handler->>QueryFunc : 调用查询函数
QueryFunc->>QueryFunc : 执行证书查询
QueryFunc-->>Handler : 返回查询结果
Handler->>Client : 200 OK + JSON响应
end
Note over Client,Logger : 错误处理和日志记录
```

**图表来源**
- [src/server/api.py:30-105](file://src/server/api.py#L30-L105)

**章节来源**
- [src/server/api.py:20-105](file://src/server/api.py#L20-L105)

### 多线程处理机制

系统采用ThreadingMixIn实现多线程并发处理：

#### 线程池配置
- 使用ThreadingMixIn使每个HTTP请求在独立线程中处理
- 守护线程模式：主程序退出时自动关闭所有工作线程
- 线程数量：根据并发请求数动态创建

#### 并发连接管理
- 每个请求独立线程，避免相互阻塞
- 支持高并发查询请求同时处理
- 线程安全：通过全局变量传递查询函数，避免共享状态

```mermaid
flowchart TD
A[HTTP请求到达] --> B{创建新线程?}
B --> |是| C[启动独立处理线程]
B --> |否| D[等待现有线程空闲]
C --> E[处理请求]
D --> E
E --> F[发送响应]
F --> G[线程结束]
subgraph "线程生命周期"
H[线程创建]
I[请求处理]
J[响应发送]
K[线程销毁]
end
C --> H
E --> I
F --> J
G --> K
```

**图表来源**
- [src/server/api.py:111-118](file://src/server/api.py#L111-L118)

**章节来源**
- [src/server/api.py:111-118](file://src/server/api.py#L111-L118)

### 错误处理策略

系统实现了多层次的错误处理机制：

#### 异常捕获
- 请求解析异常：JSONDecodeError、ValueError
- 业务逻辑异常：TimeoutError、CaptchaTimeoutError
- 系统异常：Exception基类捕获

#### 错误响应格式
统一的JSON错误响应格式：
```json
{"error": "错误消息"}
```

#### 日志记录机制
- 使用Python标准logging模块
- 记录请求信息、错误详情和性能指标
- 支持文件和控制台双重输出

**章节来源**
- [src/server/api.py:82-105](file://src/server/api.py#L82-L105)

### API使用示例

#### curl命令示例
```bash
# 查询证书
curl -X POST http://localhost:9998/query \
  -H "Content-Type: application/json" \
  -d '{"cert_number": "620524199903142558"}'

# 健康检查
curl http://localhost:9998/health
```

#### Python requests库示例
```python
import requests
import json

# 查询证书
response = requests.post(
    "http://localhost:9998/query",
    json={"cert_number": "620524199903142558"},
    timeout=600
)
print(response.json())

# 健康检查
response = requests.get("http://localhost:9998/health")
print(response.json())
```

#### JavaScript fetch API示例
```javascript
// 查询证书
fetch('http://localhost:9998/query', {
    method: 'POST',
    headers: {
        'Content-Type': 'application/json',
    },
    body: JSON.stringify({
        'cert_number': '620524199903142558'
    })
})
.then(response => response.json())
.then(data => console.log(data));

// 健康检查
fetch('http://localhost:9998/health')
.then(response => response.json())
.then(data => console.log(data));
```

**章节来源**
- [test_api.py:10-28](file://test_api.py#L10-L28)

## 依赖关系分析

系统依赖关系清晰，模块间耦合度适中：

```mermaid
graph TB
subgraph "外部依赖"
A[selenium==4.44.0]
B[Pillow==12.2.0]
C[opencv-python==4.12.0.88]
D[numpy==2.2.6]
end
subgraph "内部模块"
E[main.py]
F[src/server/api.py]
G[src/browser/query.py]
H[src/captcha/slider.py]
end
A --> G
B --> H
C --> H
D --> H
E --> F
E --> G
E --> H
F --> G
F --> H
```

**图表来源**
- [requirements.txt:1-5](file://requirements.txt#L1-L5)
- [main.py:17-22](file://main.py#L17-L22)

**章节来源**
- [requirements.txt:1-5](file://requirements.txt#L1-L5)
- [main.py:17-22](file://main.py#L17-L22)

## 性能考虑

### 连接复用
- 使用多线程处理避免连接阻塞
- 支持高并发查询请求
- 线程池大小根据系统资源动态调整

### 超时设置
- 查询超时：默认600秒（10分钟）
- 页面加载超时：默认30秒
- 验证码处理超时：可配置的最大重试次数

### 负载均衡考虑
- 单机部署建议：使用反向代理（如Nginx）进行负载均衡
- 多实例部署：通过不同的端口或域名区分
- 连接池管理：合理配置最大连接数

### 性能优化建议
1. **数据库连接池**：虽然当前项目不需要数据库，但可以考虑未来扩展
2. **缓存策略**：对频繁查询的结果进行缓存
3. **异步处理**：对于耗时操作考虑异步处理
4. **资源监控**：监控CPU、内存和网络使用情况

## 故障排除指南

### 常见错误及解决方案

#### 1. 服务器启动失败
**症状**：端口占用或权限不足
**解决方案**：
- 检查端口9998是否被占用
- 以管理员权限运行程序
- 修改SERVER_PORT常量

#### 2. 查询超时
**症状**：HTTP 500错误，日志显示超时
**解决方案**：
- 增加timeout参数
- 检查网络连接
- 验证目标网站可用性

#### 3. 验证码识别失败
**症状**：验证码处理超时或识别错误
**解决方案**：
- 增加captcha_max_retries配置
- 检查图像处理库依赖
- 验证浏览器驱动版本

#### 4. 日志文件无法写入
**症状**：日志文件创建失败
**解决方案**：
- 检查logs目录权限
- 确保磁盘空间充足
- 验证文件系统完整性

**章节来源**
- [src/server/api.py:40-56](file://src/server/api.py#L40-L56)
- [main.py:332-340](file://main.py#L332-L340)

## 结论

HTTP服务模块为特种设备证书检查器提供了完整的RESTful API接口，具有以下特点：

1. **简洁高效**：基于Python标准库实现，无需额外依赖
2. **高并发**：多线程处理机制支持高并发查询请求
3. **健壮性强**：完善的错误处理和日志记录机制
4. **易于扩展**：模块化设计便于功能扩展和维护

该模块成功地将复杂的浏览器自动化查询流程封装为简单的HTTP接口，为用户提供了一种标准化的证书查询方式。通过合理的性能优化和错误处理策略，系统能够在生产环境中稳定运行。