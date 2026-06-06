# **特种设备公示信息查询平台** API 对接文档

## 服务信息

| 项目 | 值 |
|------|-----|
| 服务地址 | `http://100.127.131.7:9998` |
| 查询接口 | `POST /query` |
| 健康检查 | `GET /health` |
| Content-Type | `application/json` |
| 字符编码 | UTF-8 |

---

## 查询接口

### 请求

```
POST /query
Content-Type: application/json
```

### 请求参数

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| cert_number | String | 是 | 从业资格证号（身份证号） |

### 请求示例

```bash
curl -X POST http://100.127.131.7:9998/query \
  -H "Content-Type: application/json" \
  -d '{"cert_number": "620524199903142558"}'
```

---

## 响应说明

### 响应格式

```json
{
  "success": true/false,
  "cert_number": "证号",
  "message": "结果描述",
  "data": { ... } / null
}
```

### 响应字段

| 字段名 | 类型 | 说明 |
|--------|------|------|
| success | Boolean | 查询是否成功 |
| cert_number | String | 请求的证号 |
| message | String | 结果描述信息 |
| data | Object/null | 查询结果数据，失败时为 null |

---

## 响应情况汇总

### 1. 查询成功

证件存在，返回到期日期。

```json
{
  "success": true,
  "cert_number": "620524199903142558",
  "message": "查询成功",
  "data": {
    "expiry_date": "2029-10-31"
  }
}
```

### 2. 证件不存在

证号格式正确但系统中无此证件。

```json
{
  "success": false,
  "cert_number": "110101199001011234",
  "message": "证件不存在",
  "data": null
}
```

### 3. 服务繁忙（并发超限）

当前处理请求数已达上限（默认 5 个并发），需稍后重试。

**HTTP Status: 429**

```json
{
  "error": "服务繁忙，当前处理请求数已达上限，请稍后重试",
  "max_concurrent": 5
}
```

> 建议：收到 429 后等待 30 秒重试

### 4. 参数错误

#### 4.1 cert_number 为空

```json
{
  "error": "cert_number 参数不能为空"
}
```

#### 4.2 请求体格式错误

```json
{
  "error": "请求体格式错误"
}
```

### 5. 服务异常

#### 5.1 页面加载超时

无法访问查询平台，可能是网络问题或目标网站故障。

```json
{
  "success": false,
  "cert_number": "620524199903142558",
  "message": "无法打开公示信息查询平台",
  "data": null
}
```

#### 5.2 验证码获取超时

无法获取验证码，可能是验证码服务故障。

```json
{
  "success": false,
  "cert_number": "620524199903142558",
  "message": "无法获取公示信息查询平台的验证码",
  "data": null
}
```

#### 5.3 查询失败（重试耗尽）

验证码识别多次失败。

```json
{
  "success": false,
  "cert_number": "620524199903142558",
  "message": "查询失败，已重试 10 次",
  "data": null
}
```

#### 5.4 内部错误

```json
{
  "error": "具体错误信息"
}
```

---

## Java 调用示例

### 使用 HttpClient

```java
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;

public class CertCheckerClient {
    private static final String BASE_URL = "http://100.127.131.7:9998";
    private static final HttpClient httpClient = HttpClient.newHttpClient();

    public static CertResult query(String certNumber) throws Exception {
        String json = String.format("{\"cert_number\": \"%s\"}", certNumber);
        
        HttpRequest request = HttpRequest.newBuilder()
            .uri(URI.create(BASE_URL + "/query"))
            .header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(json))
            .build();

        HttpResponse<String> response = httpClient.send(request, 
            HttpResponse.BodyHandlers.ofString());

        // 解析响应
        if (response.statusCode() == 429) {
            // 服务繁忙，建议重试
            throw new RuntimeException("服务繁忙，请稍后重试");
        }

        // 使用 JSON 库解析（如 Jackson、Gson）
        // 这里简单返回原始响应
        return parseResponse(response.body());
    }
}
```

### 使用 OkHttp

```java
import okhttp3.*;
import com.google.gson.Gson;

public class CertCheckerClient {
    private static final String BASE_URL = "http://100.127.131.7:9998";
    private static final OkHttpClient client = new OkHttpClient();
    private static final Gson gson = new Gson();

    public static CertResponse query(String certNumber) throws Exception {
        String json = gson.toJson(new QueryRequest(certNumber));
        
        RequestBody body = RequestBody.create(json, 
            MediaType.parse("application/json"));
        
        Request request = new Request.Builder()
            .url(BASE_URL + "/query")
            .post(body)
            .build();

        try (Response response = client.newCall(request).execute()) {
            String responseBody = response.body().string();
            return gson.fromJson(responseBody, CertResponse.class);
        }
    }
}

// 响应类
class CertResponse {
    boolean success;
    String cert_number;
    String message;
    CertData data;
    String error;
}

class CertData {
    String expiry_date;
}

class QueryRequest {
    String cert_number;
    QueryRequest(String certNumber) {
        this.cert_number = certNumber;
    }
}
```

---

## 健康检查

```
GET /health
```

### 响应

```json
{
  "status": "ok"
}
```

---

## 注意事项

1. **超时设置**：单次查询涉及验证码识别，建议客户端超时设为 **60 秒**
2. **并发限制**：默认最大 5 个并发请求，超出返回 429
3. **重试机制**：收到 429 响应时，建议等待 30 秒后重试
4. **字符编码**：请求和响应均使用 UTF-8 编码
