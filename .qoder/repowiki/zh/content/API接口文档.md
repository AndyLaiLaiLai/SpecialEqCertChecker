# API接口文档

<cite>
**本文档引用的文件**
- [main.py](file://main.py)
- [src/server/api.py](file://src/server/api.py)
- [src/browser/query.py](file://src/browser/query.py)
- [src/captcha/slider.py](file://src/captcha/slider.py)
- [test_api.py](file://test_api.py)
- [requirements.txt](file://requirements.txt)
- [files/config.json](file://files/config.json)
- [docs/说明.txt](file://docs/说明.txt)
</cite>

## 目录
1. [简介](#简介)
2. [项目结构](#项目结构)
3. [核心组件](#核心组件)
4. [架构概览](#架构概览)
5. [详细接口规范](#详细接口规范)
6. [依赖关系分析](#依赖关系分析)
7. [性能考虑](#性能考虑)
8. [故障排除指南](#故障排除指南)
9. [结论](#结论)

## 简介

SpecialEqCertChecker是一个基于Python开发的特种设备证书查询API服务。该项目提供了一个RESTful API接口，用于查询从业资格证书的有效期信息。系统集成了Selenium自动化浏览器、智能验证码识别算法和多线程HTTP服务器，能够自动完成复杂的网页交互和数据提取任务。

该API服务的主要特点包括：
- 提供简洁的RESTful接口设计
- 内置智能验证码识别和拖动处理
- 支持并发请求处理
- 完善的日志记录和错误处理机制
- 自动化的浏览器生命周期管理

## 项目结构

项目采用模块化设计，主要包含以下核心目录和文件：

```mermaid
graph TB
subgraph "项目根目录"
MAIN[main.py<br/>主入口程序]
REQ[requirements.txt<br/>依赖包配置]
CFG[files/config.json<br/>应用配置]
DOC[docs/说明.txt<br/>运行说明]
end
subgraph "源代码模块"
SERVER[src/server/<br/>HTTP服务器模块]
BROWSER[src/browser/<br/>浏览器操作模块]
CAPTCHA[src/captcha/<br/>验证码处理模块]
end
subgraph "服务器模块"
API[api.py<br/>HTTP API处理器]
end
subgraph "浏览器模块"
DRIVER[driver.py<br/>浏览器驱动]
QUERY[query.py<br/>查询操作]
end
subgraph "验证码模块"
SLIDER[slider.py<br/>滑块处理]
end
MAIN --> SERVER
MAIN --> BROWSER
MAIN --> CAPTCHA
SERVER --> API
BROWSER --> DRIVER
BROWSER --> QUERY
CAPTCHA --> SLIDER
```

**图表来源**
- [main.py:1-318](file://main.py#L1-L318)
- [src/server/api.py:1-158](file://src/server/api.py#L1-L158)
- [src/browser/query.py:1-102](file://src/browser/query.py#L1-L102)
- [src/captcha/slider.py:1-1475](file://src/captcha/slider.py#L1-L1475)

**章节来源**
- [main.py:1-318](file://main.py#L1-L318)
- [requirements.txt:1-5](file://requirements.txt#L1-L5)
- [files/config.json:1-7](file://files/config.json#L1-L7)

## 核心组件

### HTTP服务器组件

系统使用Python标准库的HTTPServer构建了轻量级的Web服务器，支持多线程并发处理：

- **端口配置**: 默认监听9998端口
- **多线程支持**: 使用ThreadingMixIn实现并发请求处理
- **请求路由**: 支持POST /query和GET /health两个核心接口
- **响应格式**: 统一使用JSON格式返回

### 浏览器自动化组件

集成Selenium WebDriver实现网页自动化操作：

- **浏览器驱动**: Chrome浏览器，支持无头模式
- **页面操作**: 自动填写表单、点击按钮、处理弹窗
- **元素定位**: 使用CSS选择器和XPath进行精准定位
- **等待机制**: 显式等待确保页面元素加载完成

### 验证码识别组件

实现了复杂的拼图验证码识别算法：

- **多算法融合**: Alpha通道匹配、边缘检测、颜色直方图等多种识别方法
- **智能拖动**: 生成符合人类行为的拖动轨迹
- **容错处理**: 支持多次重试和自动刷新
- **置信度评估**: 提供识别结果的可信度评分

**章节来源**
- [src/server/api.py:16-158](file://src/server/api.py#L16-L158)
- [src/browser/query.py:17-102](file://src/browser/query.py#L17-L102)
- [src/captcha/slider.py:146-1475](file://src/captcha/slider.py#L146-L1475)

## 架构概览

系统采用分层架构设计，各组件职责明确：

```mermaid
sequenceDiagram
participant Client as 客户端应用
participant API as HTTP API处理器
participant Query as 查询处理器
participant Browser as 浏览器驱动
participant Captcha as 验证码处理
participant Target as 目标网站
Client->>API : POST /query {cert_number}
API->>Query : 验证并解析请求
Query->>Browser : 初始化Chrome驱动
Browser->>Target : 打开查询页面
Target-->>Browser : 加载页面完成
Browser->>Target : 填写证号并点击查询
Target-->>Browser : 弹出验证码
Browser->>Captcha : 处理验证码识别
Captcha->>Target : 拖动滑块验证
Target-->>Captcha : 验证结果
Captcha-->>Browser : 返回识别结果
Browser->>Target : 获取查询结果
Target-->>Browser : 返回到期日期
Browser-->>Query : 返回查询数据
Query-->>API : 格式化响应
API-->>Client : JSON响应
Client->>API : GET /health
API-->>Client : {"status" : "ok"}
```

**图表来源**
- [src/server/api.py:30-89](file://src/server/api.py#L30-L89)
- [src/browser/query.py:90-102](file://src/browser/query.py#L90-L102)
- [src/captcha/slider.py:1392-1475](file://src/captcha/slider.py#L1392-L1475)

系统架构的关键特性：
- **异步处理**: 使用多线程处理并发请求
- **错误隔离**: 各组件独立处理错误，避免级联故障
- **资源管理**: 自动化的浏览器生命周期管理
- **监控日志**: 完善的日志记录系统

## 详细接口规范

### POST /query 证书查询接口

#### 接口概述
该接口用于查询特种设备从业资格证书的有效期信息。系统会自动完成浏览器初始化、页面交互、验证码识别和数据提取等复杂操作。

#### 请求规范

**HTTP方法**: POST
**URL**: `http://localhost:9998/query`
**Content-Type**: `application/json`

#### 请求参数

| 参数名 | 类型 | 必填 | 描述 | 示例 |
|--------|------|------|------|------|
| cert_number | string | 是 | 从业资格证号 | "620524199903142558" |

**请求格式**: JSON Schema
```json
{
  "$schema": "http://json-schema.org/draft-04/schema#",
  "type": "object",
  "properties": {
    "cert_number": {
      "type": "string",
      "pattern": "^[0-9]{18}$",
      "description": "18位数字的身份证号码"
    }
  },
  "required": ["cert_number"],
  "additionalProperties": false
}
```

#### 成功响应

**状态码**: 200 OK

**响应格式**: JSON
```json
{
  "success": true,
  "cert_number": "620524199903142558",
  "message": "查询成功",
  "data": {
    "expiry_date": "2025-12-31"
  }
}
```

**响应参数说明**:

| 字段名 | 类型 | 描述 |
|--------|------|------|
| success | boolean | 查询是否成功 |
| cert_number | string | 输入的证号 |
| message | string | 业务状态描述 |
| data | object | 查询结果数据 |
| data.expiry_date | string | 证书到期日期，格式YYYY-MM-DD |

#### 错误响应

**400 Bad Request** - 请求参数错误
```json
{
  "error": "cert_number 参数不能为空"
}
```

**400 Bad Request** - JSON格式错误
```json
{
  "error": "请求体格式错误"
}
```

**500 Internal Server Error** - 服务器内部错误
```json
{
  "error": "查询功能未初始化"
}
```

**500 Internal Server Error** - 查询过程异常
```json
{
  "error": "查询出错: 具体错误信息"
}
```

#### 使用示例

**成功查询示例**:
```bash
curl -X POST http://localhost:9998/query \
  -H "Content-Type: application/json" \
  -d '{"cert_number": "620524199903142558"}'
```

**响应示例**:
```json
{
  "success": true,
  "cert_number": "620524199903142558",
  "message": "查询成功",
  "data": {
    "expiry_date": "2025-12-31"
  }
}
```

**查询不存在的证书**:
```json
{
  "success": false,
  "cert_number": "123456789012345678",
  "message": "证件不存在",
  "data": null
}
```

#### 处理流程

```mermaid
flowchart TD
Start([收到查询请求]) --> Validate["验证请求参数"]
Validate --> ParamValid{"参数有效?"}
ParamValid --> |否| Send400["返回400错误"]
ParamValid --> |是| InitDriver["初始化浏览器驱动"]
InitDriver --> OpenPage["打开查询页面"]
OpenPage --> FillNumber["填写证号"]
FillNumber --> ClickQuery["点击查询按钮"]
ClickQuery --> WaitCaptcha["等待验证码弹窗"]
WaitCaptcha --> HasCaptcha{"验证码出现?"}
HasCaptcha --> |否| Retry["重试或返回错误"]
HasCaptcha --> |是| ProcessCaptcha["处理验证码"]
ProcessCaptcha --> VerifySuccess{"验证成功?"}
VerifySuccess --> |否| RetryCaptcha["重试验证码"]
VerifySuccess --> |是| ExtractData["提取到期日期"]
RetryCaptcha --> MaxRetry{"达到最大重试次数?"}
MaxRetry --> |是| ReturnFail["返回查询失败"]
MaxRetry --> |否| ProcessCaptcha
ExtractData --> Success["返回查询成功"]
Send400 --> End([结束])
ReturnFail --> End
Success --> End
Retry --> End
```

**图表来源**
- [src/server/api.py:58-89](file://src/server/api.py#L58-L89)
- [src/browser/query.py:90-102](file://src/browser/query.py#L90-L102)
- [src/captcha/slider.py:1392-1475](file://src/captcha/slider.py#L1392-L1475)

### GET /health 健康检查接口

#### 接口概述
该接口用于检查API服务的健康状态，确认服务正常运行。

#### 请求规范

**HTTP方法**: GET
**URL**: `http://localhost:9998/health`

#### 响应规范

**状态码**: 200 OK
**响应格式**: JSON
```json
{
  "status": "ok"
}
```

#### 使用示例

**健康检查**:
```bash
curl http://localhost:9998/health
```

**响应示例**:
```json
{
  "status": "ok"
}
```

#### 错误处理

该接口相对简单，主要的错误情况包括：
- **404 Not Found**: 访问了不存在的路径
- **500 Internal Server Error**: 服务器内部异常

**章节来源**
- [src/server/api.py:44-56](file://src/server/api.py#L44-L56)

## 依赖关系分析

### 外部依赖

项目使用以下核心依赖包：

```mermaid
graph TB
subgraph "核心依赖"
SELENIUM[selenium==4.44.0<br/>浏览器自动化]
PYPNG[Pillow==12.2.0<br/>图像处理]
OPENCV[opencv-python==4.12.0.88<br/>计算机视觉]
NUMPY[numpy==2.2.6<br/>数值计算]
end
subgraph "项目模块"
MAIN[main.py]
API[api.py]
QUERY[query.py]
SLIDER[slider.py]
end
MAIN --> SELENIUM
API --> SELENIUM
QUERY --> SELENIUM
SLIDER --> PYPNG
SLIDER --> OPENCV
SLIDER --> NUMPY
```

**图表来源**
- [requirements.txt:1-5](file://requirements.txt#L1-L5)

### 内部模块依赖

```mermaid
graph TB
MAIN[main.py] --> API[src/server/api.py]
MAIN --> QUERY[src/browser/query.py]
MAIN --> SLIDER[src/captcha/slider.py]
API --> QUERY
API --> SLIDER
QUERY --> SLIDER
```

**图表来源**
- [main.py:19-22](file://main.py#L19-L22)
- [src/server/api.py:20-26](file://src/server/api.py#L20-L26)

**章节来源**
- [requirements.txt:1-5](file://requirements.txt#L1-L5)
- [main.py:19-22](file://main.py#L19-L22)

## 性能考虑

### 并发处理

系统采用多线程架构处理并发请求：
- **ThreadingMixIn**: 每个HTTP请求在独立线程中处理
- **守护线程**: 主程序退出时自动清理线程资源
- **线程池管理**: 避免过多线程导致的资源竞争

### 浏览器资源管理

```mermaid
sequenceDiagram
participant Thread as 工作线程
participant Driver as 浏览器驱动
participant Pool as 驱动池
participant GC as 垃圾回收
Thread->>Pool : 获取浏览器实例
Pool-->>Thread : 返回可用驱动
Thread->>Driver : 执行查询操作
Thread->>Driver : 释放驱动资源
Driver->>Pool : 归还到池中
GC->>Driver : 定期清理未使用驱动
```

**图表来源**
- [src/server/api.py:113-158](file://src/server/api.py#L113-L158)

### 性能优化策略

1. **显式等待**: 使用WebDriverWait替代固定sleep，提高响应速度
2. **JavaScript批量操作**: 使用execute_script一次性设置24个输入框
3. **智能重试**: 验证码识别失败时自动刷新图片，提高成功率
4. **资源复用**: 浏览器驱动实例的生命周期管理

## 故障排除指南

### 常见问题及解决方案

#### 1. 服务启动失败

**问题**: 启动时出现端口占用错误
**解决方案**: 
- 检查端口9998是否被其他程序占用
- 修改SERVER_PORT配置或重启系统

**问题**: 依赖包安装失败
**解决方案**:
- 确保网络连接正常
- 使用pip install -r requirements.txt重新安装

#### 2. 查询接口异常

**问题**: POST /query返回400错误
**解决方法**:
- 检查cert_number参数格式是否正确
- 确保请求体为有效的JSON格式

**问题**: 查询超时或失败
**解决方法**:
- 检查网络连接是否稳定
- 确认目标网站可以正常访问
- 查看日志文件获取详细错误信息

#### 3. 验证码识别失败

**问题**: 验证码识别准确率低
**解决方法**:
- 确保Chrome浏览器版本兼容
- 检查图像处理库是否正确安装
- 调整验证码识别算法参数

#### 4. 日志和监控

系统会在`logs/年份/日期.log`文件中记录详细的操作日志：
- 查询请求的详细流程
- 错误发生的具体位置
- 性能相关的统计信息

**章节来源**
- [main.py:31-71](file://main.py#L31-L71)
- [src/server/api.py:108-111](file://src/server/api.py#L108-L111)

### 错误码对照表

| 状态码 | 错误类型 | 可能原因 | 解决方案 |
|--------|----------|----------|----------|
| 200 | 成功 | 查询正常完成 | 正常响应，无需处理 |
| 400 | 参数错误 | 请求格式不正确 | 检查请求参数和格式 |
| 404 | 路径不存在 | 访问了不存在的接口 | 确认正确的API路径 |
| 500 | 服务器错误 | 系统内部异常 | 检查日志文件，重启服务 |

### 最佳实践建议

1. **请求重试机制**: 对于临时性网络错误，建议实现指数退避重试
2. **超时设置**: 为API调用设置合理的超时时间（建议30-60秒）
3. **并发控制**: 控制并发请求数量，避免系统过载
4. **错误监控**: 建立完善的错误监控和告警机制
5. **日志管理**: 定期清理日志文件，避免磁盘空间不足

**章节来源**
- [test_api.py:1-29](file://test_api.py#L1-L29)
- [docs/说明.txt:1-4](file://docs/说明.txt#L1-L4)

## 结论

SpecialEqCertChecker提供了一个功能完整、设计合理的RESTful API服务，能够满足特种设备证书查询的需求。系统的主要优势包括：

1. **简洁的接口设计**: 仅提供两个核心接口，易于理解和使用
2. **强大的功能实现**: 集成了复杂的浏览器自动化和智能验证码识别
3. **良好的扩展性**: 模块化设计便于功能扩展和维护
4. **完善的错误处理**: 提供详细的错误信息和恢复机制

对于API使用者，建议：
- 在生产环境中合理配置超时时间和重试策略
- 建立完善的监控和日志系统
- 根据实际需求调整并发处理能力
- 定期更新依赖包以获得最新的安全补丁

该API服务为各种客户端应用提供了可靠的证书查询能力，能够有效提升业务系统的自动化水平和用户体验。