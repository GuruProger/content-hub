## **JWT Authentication API**

**Base URL:** `http://127.0.0.1:8000/jwt`

### **Login**

**POST** `/login/`

Authenticates a user and returns a JWT token.

#### Request Content Type:

`application/x-www-form-urlencoded`

#### Form Parameters:

| Parameter  | Type   | Required | Description     |  
|------------|--------|----------|-----------------|  
| `username` | string | yes      | User's username |  
| `password` | string | yes      | User's password |  

#### Example Request:

```bash  
curl -X 'POST' \  
  'http://0.0.0.0:8000/jwt/login/' \  
  -H 'accept: application/json' \  
  -H 'Content-Type: application/x-www-form-urlencoded' \  
  -d 'username=johndoe&password=securepassword123'  
```  

#### Responses:

| Code | Description                                 |  
|------|---------------------------------------------|  
| 200  | ✅ Authentication successful, token received |  
| 401  | ❌ Invalid credentials                       |  

#### Example Success Response:

```json  
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "Bearer"
}  
```  

### **Register**

**POST** `/register/`

Registers a new user and returns a JWT token.

#### Request Content Type:

`application/json`

#### Request Body Parameters:   

| Parameter  | Type   | Required | Description     |  
|------------|--------|----------|-----------------|  
| `username` | string | yes      | User's username |  
| `email`    | string | yes      | User's email    |  
| `password` | string | yes      | User's password |  

#### Example Request:

```bash  
curl -X 'POST' \  
  'http://0.0.0.0:8000/jwt/register/' \  
  -H 'accept: application/json' \  
  -H 'Content-Type: application/json' \  
  -d '{"username": "newuser", "email": "new@example.com", "password": "securepassword123"}'  
```  

#### Responses:

| Code | Description                                    |  
|------|------------------------------------------------|  
| 201  | ✅ User registered successfully, token received |  
| 400  | ❌ Username or email already exists             |  

#### Example Success Response:

```json  
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "Bearer"
}  
```  

### **Check Authenticated User**

**GET** `/users/me/`

Retrieves information about the currently authenticated user.

#### Headers:

| Header          | Value            | Required | Description                  |  
|-----------------|------------------|----------|------------------------------|  
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |  

#### Example Request:

```bash  
curl -X 'GET' \  
  'http://0.0.0.0:8000/jwt/users/me/' \  
  -H 'accept: application/json' \  
  -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...'  
```  

#### Responses:

| Code | Description                               |  
|------|-------------------------------------------|  
| 200  | ✅ Successfully retrieved user information |  
| 401  | ❌ Invalid or missing token                |  

#### Example Success Response:

```json  
{
  "username": "johndoe",
  "email": "john@example.com",
  "logged_in_at": "2023-05-01T15:30:45.123456Z"
}  
```  

---

## **Users API**

**Base URL:** `http://127.0.0.1:8000/api/v1/users`

### **Create User**

**POST** `/`

Creates a new user account. Supports optional avatar upload.

#### Request Content Type:

`multipart/form-data`

#### Form Data Parameters:

| Parameter  | Type   | Required | Description                         |
|------------|--------|----------|-------------------------------------|
| `username` | string | yes      | Unique username (max 50 characters) |
| `email`    | email  | yes      | Valid email address                 |
| `bio`      | string | no       | Optional bio (max 1000 characters)  |
| `password` | string | yes      | Password (8–30 characters)          |
| `avatar`   | file   | no       | Optional avatar image (binary file) |

#### Example Request:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/users \  
  -H 'accept: application/json' \  
  -H 'Content-Type: multipart/form-data' \  
  -F "username=johndoe" \  
  -F "email=john@example.com" \  
  -F "password=securepassword123" \  
  -F "bio=Just a regular guy" \  
  -F 'avatar=@avatar.jpg;type=image/jpeg'
```

#### Responses:

| Code | Description                                    |
|------|------------------------------------------------|
| 201  | ✅ User successfully created                    |
| 400  | ❌ Avatar validation error                      |
| 409  | ❌ Email or username already exists             |
| 413  | ❌ Avatar file size too large                   |
| 415  | ❌ Avatar file is not a valid image             |
| 422  | ❌ Validation error (invalid or missing fields) |
| 500  | ❌ Internal server/database error               |

#### Example Success Response:

```json
{
  "username": "johndoe",
  "email": "john@example.com",
  "bio": "Just a regular guy",
  "id": 1,
  "created_at": "2025-04-16T19:05:27.993045",
  "rating": 0,
  "is_admin": false,
  "avatar": true,
  "status": "active"
}
```

#### Error Responses:

Username conflict

```json
{
  "detail": {
    "loc": "username",
    "msg": "Username already exists"
  }
}
```

Email conflict

```json
{
  "detail": {
    "loc": "email",
    "msg": "Email already exists"
  }
}
```

Unsupported File Type

```json  
{
  "detail": {
    "loc": "avatar",
    "msg": "File must be an image"
  }
}  
```  

> ℹ️ `avatar` returns a boolean (`true` if uploaded, otherwise `false`).

---

### **Get User by ID**

**GET** `/{user_id}`

Fetches user data by ID. If the user has an avatar, it is returned as a base64 string.

#### URL Parameters:

| Parameter | Type | Required | Description           |
|-----------|------|----------|-----------------------|
| `user_id` | int  | yes      | ID of the target user |

#### Example Request:

```bash
curl -X 'GET' \
  'http://0.0.0.0:8000/api/v1/users/1' \
  -H 'accept: application/json'
```

#### Responses:

| Code | Description                      |
|------|----------------------------------|
| 200  | ✅ User found                     |
| 404  | ❌ User not found                 |
| 422  | ❌ Invalid `user_id` format       |
| 500  | ❌ Internal server/database error |

#### Example Response:

```json
{
  "id": 1,
  "username": "johndoe",
  "email": "john@example.com",
  "bio": "Just a regular guy",
  "created_at": "2025-04-16T18:55:36.719610",
  "rating": 0,
  "is_admin": false,
  "avatar": "/9j/4AAQSkZJRgABAQEAZ...Po//9k=",
  "status": "active"
}
```

> ℹ️ `avatar` will contain a base64-encoded image string if uploaded.

---

### **Update User**

**PATCH** `/{user_id}`

Updates user profile fields. All fields are optional. Avatar can also be replaced.

**Authentication required**: User can only update their own profile.

#### Request Content Type:

`multipart/form-data`

#### URL Parameters:

| Parameter | Type | Required | Description           |
|-----------|------|----------|-----------------------|
| `user_id` | int  | yes      | ID of the target user |

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Form Data Parameters (optional):

| Parameter  | Type   | Description                        |
|------------|--------|------------------------------------|
| `username` | string | New username (max 50 characters)   |
| `email`    | email  | New email address                  |
| `bio`      | string | Updated bio (max 1000 characters)  |
| `password` | string | New password (8–30 characters)     |
| `avatar`   | file   | Replace avatar image (binary file) |

#### Example Request:

```bash
curl -X 'PATCH' \
  'http://0.0.0.0:8000/api/v1/users/1' \
  -H 'accept: application/json' \
  -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...' \
  -H 'Content-Type: multipart/form-data' \
  -F 'username=johndoe_updated' \
  -F 'email=john_updated@example.com' \
  -F 'bio='
```

#### Responses:

| Code | Description                        |
|------|------------------------------------|
| 200  | ✅ User successfully updated        |
| 400  | ❌ Avatar validation error          |
| 403  | ❌ Forbidden                        |
| 404  | ❌ User not found                   |
| 409  | ❌ Email or username already exists |
| 413  | ❌ Avatar file size too large       |
| 415  | ❌ Avatar file is not a valid image |
| 422  | ❌ Invalid input or bad format      |
| 500  | ❌ Database error                   |

#### Example Response:

```json
{
  "username": "johndoe_updated",
  "email": "john_updated@example.com",
  "bio": "",
  "id": 1,
  "created_at": "2025-04-16T18:55:36.719610",
  "rating": 0,
  "is_admin": false,
  "avatar": true,
  "status": "active"
}
```

#### Example Error (403):

```json
{
  "detail": "No access."
}
```

---

### **Delete User**

**DELETE** `/{user_id}`

Soft-deletes a user by marking them as deleted in the database.

**Authentication required**: User can only delete свой собственный профиль.

#### URL Parameters:

| Parameter | Type | Required | Description           |
|-----------|------|----------|-----------------------|
| `user_id` | int  | yes      | ID of the target user |

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Example Request:

```bash
curl -X 'DELETE' \
  'http://0.0.0.0:8000/api/v1/users/1' \
  -H 'accept: */*' \
  -H 'Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...'
```

#### Responses:

| Code | Description                                    |
|------|------------------------------------------------|
| 204  | ✅ User successfully deleted (no response body) |
| 403  | ❌ Forbidden (не ваш профиль)                   |
| 404  | ❌ User not found                               |
| 422  | ❌ Invalid `user_id` format                     |
| 500  | ❌ Internal server error                        |

#### Example Error:

```json
{
  "detail": "No access."
}
```

---

### Additional Notes

| Feature                | Description                                                                |
|------------------------|----------------------------------------------------------------------------|
| **Soft Delete**        | Users are marked as deleted (`status = DELETED`) instead of being removed. |
| **Avatar in response** | In GET — base64, in the rest — boolean true/false                          |
| **Authentication**     | Update and Delete operations require authentication                        |

**Base URL:** `http://127.0.0.1:8000/api/v1/users`

### **Create User**

**POST** `/`

Creates a new user account. Supports optional avatar upload.

#### Request Content Type:

`multipart/form-data`

#### Form Data Parameters:

| Parameter  | Type   | Required | Description                         |
|------------|--------|----------|-------------------------------------|
| `username` | string | yes      | Unique username (max 50 characters) |
| `email`    | email  | yes      | Valid email address                 |
| `bio`      | string | no       | Optional bio (max 1000 characters)  |
| `password` | string | yes      | Password (8–30 characters)          |
| `avatar`   | file   | no       | Optional avatar image (binary file) |

#### Example Request:

```bash
curl -X POST http://127.0.0.1:8000/api/v1/users \  
  -H 'accept: application/json' \  
  -H 'Content-Type: multipart/form-data' \  
  -F "username=johndoe" \  
  -F "email=john@example.com" \  
  -F "password=securepassword123" \  
  -F "bio=Just a regular guy" \  
  -F 'avatar=@avatar.jpg;type=image/jpeg'
```

#### Responses:

| Code | Description                                    |
|------|------------------------------------------------|
| 201  | ✅ User successfully created                    |
| 400  | ❌ Avatar validation error                      |
| 409  | ❌ Email or username already exists             |
| 413  | ❌ Avatar file size too large                   |
| 415  | ❌ Avatar file is not a valid image             |
| 422  | ❌ Validation error (invalid or missing fields) |
| 500  | ❌ Internal server/database error               |

#### Example Success Response:

```json
{
  "username": "johndoe",
  "email": "john@example.com",
  "bio": "Just a regular guy",
  "id": 1,
  "created_at": "2025-04-16T19:05:27.993045",
  "rating": 0,
  "is_admin": false,
  "avatar": true,
  "status": "active"
}
```

#### Error Responses:

Username conflict

```json
{
  "detail": {
    "loc": "username",
    "msg": "Username already exists"
  }
}
```

Email conflict

```json
{
  "detail": {
    "loc": "email",
    "msg": "Email already exists"
  }
}
```

Unsupported File Type

```json  
{
  "detail": {
    "loc": "avatar",
    "msg": "File must be an image"
  }
}  
```  

> ℹ️ `avatar` returns a boolean (`true` if uploaded, otherwise `false`).

---

### **Get User by ID**

**GET** `/{user_id}`

Fetches user data by ID. If the user has an avatar, it is returned as a base64 string.

#### URL Parameters:

| Parameter | Type | Required | Description           |
|-----------|------|----------|-----------------------|
| `user_id` | int  | yes      | ID of the target user |

#### Example Request:

```bash
curl -X 'GET' \
  'http://0.0.0.0:8000/api/v1/users/1' \
  -H 'accept: application/json'
```

#### Responses:

| Code | Description                      |
|------|----------------------------------|
| 200  | ✅ User found                     |
| 404  | ❌ User not found                 |
| 422  | ❌ Invalid `user_id` format       |
| 500  | ❌ Internal server/database error |

#### Example Response:

```json
{
  "id": 1,
  "username": "johndoe",
  "email": "john@example.com",
  "bio": "Just a regular guy",
  "created_at": "2025-04-16T18:55:36.719610",
  "rating": 0,
  "is_admin": false,
  "avatar": "/9j/4AAQSkZJRgABAQEAZ...Po//9k=",
  "status": "active"
}
```

> ℹ️ `avatar` will contain a base64-encoded image string if uploaded.

---

### **Update User**

**PATCH** `/{user_id}`

Updates user profile fields. All fields are optional. Avatar can also be replaced.

#### Request Content Type:

`multipart/form-data`

#### URL Parameters:

| Parameter | Type | Required | Description           |
|-----------|------|----------|-----------------------|
| `user_id` | int  | yes      | ID of the target user |

#### Form Data Parameters (optional):

| Parameter  | Type   | Description                        |
|------------|--------|------------------------------------|
| `username` | string | New username (max 50 characters)   |
| `email`    | email  | New email address                  |
| `bio`      | string | Updated bio (max 1000 characters)  |
| `password` | string | New password (8–30 characters)     |
| `avatar`   | file   | Replace avatar image (binary file) |

#### Example Request:

```bash
curl -X 'PATCH' \
  'http://0.0.0.0:8000/api/v1/users/1' \
  -H 'accept: application/json' \
  -H 'Content-Type: multipart/form-data' \
  -F 'username=johndoe_updated' \
  -F 'email=john_updated@example.com' \
  -F 'bio='
```

#### Responses:

| Code | Description                        |
|------|------------------------------------|
| 200  | ✅ User successfully updated        |
| 400  | ❌ Avatar validation error          |
| 404  | ❌ User not found                   |
| 409  | ❌ Email or username already exists |
| 413  | ❌ Avatar file size too large       |
| 415  | ❌ Avatar file is not a valid image |
| 422  | ❌ Invalid input or bad format      |
| 500  | ❌ Database error                   |

#### Example Response:

```json
{
  "username": "johndoe_updated",
  "email": "john_updated@example.com",
  "bio": "",
  "id": 1,
  "created_at": "2025-04-16T18:55:36.719610",
  "rating": 0,
  "is_admin": false,
  "avatar": true,
  "status": "active"
}
```

---

### **Delete User**

**DELETE** `/{user_id}`

Soft-deletes a user by marking them as deleted in the database.

#### URL Parameters:

| Parameter | Type | Required | Description           |
|-----------|------|----------|-----------------------|
| `user_id` | int  | yes      | ID of the target user |

#### Example Request:

```bash
curl -X 'DELETE' \
  'http://0.0.0.0:8000/api/v1/users/1' \
  -H 'accept: */*'
```

#### Responses:

| Code | Description                                    |
|------|------------------------------------------------|
| 204  | ✅ User successfully deleted (no response body) |
| 404  | ❌ User not found                               |
| 422  | ❌ Invalid `user_id` format                     |
| 500  | ❌ Internal server error                        |

#### Example Error:

```json
{
  "detail": "User not found"
}
```

---

### Additional Notes

| Feature                | Description                                                                |
|------------------------|----------------------------------------------------------------------------|
| **Soft Delete**        | Users are marked as deleted (`status = DELETED`) instead of being removed. |
| **Avatar in response** | In GET — base64, in the rest — boolean true/false                          |

## **Articles API**

**Base URL:** `http://127.0.0.1:8000/api/v1/articles`

### **Create Article**

**POST** `/`

Creates a new article.

#### Request Body Parameters:

| Parameter      | Type       | Required | Description                         |  
|----------------|------------|----------|-------------------------------------|  
| `title`        | `string`   | yes      | Article title (max. 255 characters) |  
| `content`      | `string`   | yes      | Article content                     |  
| `user_id`      | `int`      | yes      | ID of the author (user)             |  
| `is_published` | `boolean`  | no       | Published status (default: `false`) |  
| `tags`         | `string[]` | no       | Array of tag names                  |  

#### Example Request:

```http  
POST /api/v1/articles  
Content-Type: application/json  
  
{  
  "title": "My First Article",  
  "content": "This is the content of the article.",  
  "user_id": 1,  
  "is_published": true,
  "tags": ["programming", "python", "fastapi"]
}  
```  

#### Responses:

- **201 Created** — article successfully created.
- **400 Bad Request** — invalid request data.
- **500 Internal Server Error** — server error.

#### Example Successful Response (201):

```json  
{
  "id": 10,
  "title": "My First Article",
  "content": "This is the content of the article.",
  "user_id": 1,
  "created_at": "2025-03-21T12:30:00.000001",
  "updated_at": "2025-03-21T12:30:00.000001",
  "rating": 0,
  "is_published": true,
  "tags": [
    {
      "id": 1,
      "name": "programming"
    },
    {
      "id": 2,
      "name": "python"
    },
    {
      "id": 3,
      "name": "fastapi"
    }
  ]
}  
```  

### **Get Article by ID**

**GET** `/{article_id}`

Retrieve an article by its ID.

#### URL Parameters:

| Parameter    | Type  | Required | Description |  
|--------------|-------|----------|-------------|  
| `article_id` | `int` | yes      | Article ID  |  

#### Example Request:

```http  
GET /api/v1/articles/10  
```  

#### Responses:

- **200 OK** — article found and data returned.
- **404 Not Found** — article not found.
- **500 Internal Server Error** — server error.

#### Example Successful Response (200):

```json  
{
  "id": 10,
  "title": "My First Article",
  "content": "This is the content of the article.",
  "user_id": 1,
  "created_at": "2025-03-21T12:30:00.000001",
  "updated_at": "2025-03-21T12:30:00.000001",
  "rating": 0,
  "is_published": true,
  "tags": [
    {
      "id": 1,
      "name": "programming"
    },
    {
      "id": 2,
      "name": "python"
    },
    {
      "id": 3,
      "name": "fastapi"
    }
  ]
}  
```  

#### Example Error (404):

```json  
{
  "detail": "Article not found"
}  
```  

### **Get Articles by User**

**GET** `/user/{user_id}`

Retrieve all articles created by a specific user.

#### URL Parameters:

| Parameter | Type  | Required | Description |  
|-----------|-------|----------|-------------|  
| `user_id` | `int` | yes      | User ID     |  

#### Example Request:

```http  
GET /api/v1/articles/user/1  
```  

#### Responses:

- **200 OK** — list of articles returned (empty array if none).
- **500 Internal Server Error** — server error.

#### Example Successful Response (200):

```json  
[
  {
    "id": 10,
    "title": "My First Article",
    "user_id": 1,
    "created_at": "2025-03-21T12:30:00.000001",
    "updated_at": "2025-03-21T12:30:00.000001",
    "rating": 0,
    "is_published": true,
    "tags": [
      {
        "id": 1,
        "name": "programming"
      },
      {
        "id": 2,
        "name": "python"
      }
    ]
  },
  {
    "id": 11,
    "title": "Another Article",
    "user_id": 1,
    "created_at": "2025-03-21T13:00:00.000001",
    "updated_at": "2025-03-21T13:00:00.000001",
    "rating": 0,
    "is_published": false,
    "tags": [
      {
        "id": 3,
        "name": "fastapi"
      }
    ]
  }
]  
```  

### **Update Article**

**PATCH** `/{article_id}`

Update an existing article.

#### URL Parameters:

| Parameter    | Type  | Required | Description |  
|--------------|-------|----------|-------------|  
| `article_id` | `int` | yes      | Article ID  |  

#### Request Body Parameters:

All fields are optional.

| Parameter      | Type       | Required | Description                                 |  
|----------------|------------|----------|---------------------------------------------|  
| `title`        | `string`   | no       | New article title (max. 255 chars)          |  
| `content`      | `string`   | no       | New content                                 |  
| `is_published` | `boolean`  | no       | Published status                            |  
| `tags`         | `string[]` | no       | Array of tag names (replaces existing tags) |  

#### Example Request:

```http  
PATCH /api/v1/articles/10  
Content-Type: application/json  
  
{  
  "title": "Updated Article Title",  
  "is_published": true,
  "tags": ["programming", "tutorial"]
}  
```  

#### Responses:

- **200 OK** — article successfully updated.
- **404 Not Found** — article not found.
- **400 Bad Request** — invalid request data.
- **500 Internal Server Error** — server error.

#### Example Successful Response (200):

```json  
{
  "id": 10,
  "title": "Updated Article Title",
  "content": "This is the content of the article.",
  "user_id": 1,
  "created_at": "2025-03-21T12:30:00.000001",
  "updated_at": "2025-03-21T13:30:00.000001",
  "rating": 0,
  "is_published": true,
  "tags": [
    {
      "id": 1,
      "name": "programming"
    },
    {
      "id": 4,
      "name": "tutorial"
    }
  ]
}  
```  

### **Delete Article**

**DELETE** `/{article_id}`

Delete an article by ID.

#### URL Parameters:

| Parameter    | Type  | Required | Description |  
|--------------|-------|----------|-------------|  
| `article_id` | `int` | yes      | Article ID  |  

#### Example Request:

```http  
DELETE /api/v1/articles/10  
```  

#### Responses:

- **204 No Content** — article successfully deleted.
- **404 Not Found** — article not found.
- **500 Internal Server Error** — server error.

#### Example Error (404):

```json  
{
  "detail": "Article not found"
}  
```

### **Get Suggested Articles**

**GET** `/suggested/`

Retrieve a list of suggested articles with optional filtering by tags and date range.

#### Query Parameters:

| Parameter         | Type       | Required | Default | Description                                                  |
|-------------------|------------|----------|---------|--------------------------------------------------------------|
| `count`           | `int`      | no       | 5       | Number of articles to return (1-20)                          |
| `tags`            | `string[]` | no       | None    | Filter articles by tag names (repeat param for several tags) |
| `start_date`      | `string`   | no       | None    | Filter articles created after this date (format: yyyy-mm-dd) |
| `end_date`        | `string`   | no       | None    | Filter articles created before this date (format: yyyy-mm-dd)|
| `user_id`         | `int`      | no       | None    | Filter articles by author user_id                            |
| `include_content` | `bool`     | no       | false   | Include article content in response                          |

#### Example Requests:

```http  
GET /api/v1/articles/suggested/?count=3  
```  

```http
GET /api/v1/articles/suggested/?tags=python&tags=tutorial&start_date=2025-01-01&end_date=2025-03-01
```

#### Responses:

- **200 OK** — list of suggested articles returned.
- **422 Unprocessable Entity** — invalid query parameters or date format.
- **500 Internal Server Error** — server error.

#### Example Successful Response (200):

```json  
[
  {
    "id": 10,
    "title": "My First Article",
    "user_id": 1,
    "created_at": "2025-03-21T12:30:00.000001",
    "updated_at": "2025-03-21T12:30:00.000001",
    "rating": 0,
    "is_published": true,
    "tags": [
      {
        "id": 1,
        "name": "programming"
      },
      {
        "id": 2,
        "name": "python"
      }
    ]
  },
  {
    "id": 15,
    "title": "Python Tutorial",
    "user_id": 2,
    "created_at": "2025-02-21T10:30:00.000001",
    "updated_at": "2025-02-21T10:30:00.000001",
    "rating": 0,
    "is_published": true,
    "tags": [
      {
        "id": 2,
        "name": "python"
      },
      {
        "id": 4,
        "name": "tutorial"
      }
    ]
  }
]  
```
#### Error Response (422) - Invalid Date Format:

```json
{
  "detail": "Invalid start_date format. Use yyyy-mm-dd (e.g., 2023-01-01)"
}
```

---

## **Comments API**

**Base URL:** `http://127.0.0.1:8000/api/v1/comments`

A comment belongs to an article (`article_id`) and is authored by a user (`user_id`). Every comment is returned in the same shape (`CommentOut`):

| Field        | Type     | Description                          |
|--------------|----------|--------------------------------------|
| `id`         | `int`    | Comment ID                           |
| `content`    | `string` | Comment text                         |
| `article_id` | `int`    | ID of the commented article          |
| `user_id`    | `int`    | ID of the comment author             |
| `created_at` | `string` | Creation timestamp (ISO 8601)        |

**Authentication:** `POST`, `PUT` and `DELETE` require a JWT (`Authorization: Bearer <token>`). On `POST` the body `user_id` must match the authenticated user, on `PUT`/`DELETE` the authenticated user must be the comment author — otherwise `403 Forbidden`.

> ℹ️ A missing `Authorization` header returns `403 Not authenticated`; an invalid or expired token returns `401 Unauthorized`.

> ℹ️ Path parameters use an `int` converter (`/{comment_id:int}`), so a non-numeric ID is rejected with `422 Unprocessable Entity`.

### **Get Comment by ID**

**GET** `/{comment_id}`

Retrieve a single comment by its ID.

#### URL Parameters:

| Parameter    | Type  | Required | Description |
|--------------|-------|----------|-------------|
| `comment_id` | `int` | yes      | Comment ID  |

#### Example Request:

```http
GET /api/v1/comments/7
```

#### Responses:

- **200 OK** — comment found and returned.
- **404 Not Found** — comment not found.
- **422 Unprocessable Entity** — `comment_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
{
  "id": 7,
  "content": "Great article, thanks!",
  "article_id": 10,
  "user_id": 1,
  "created_at": "2025-05-02T10:15:30.123456"
}
```

#### Example Error (404):

```json
{
  "detail": "Comment not found"
}
```

### **Create Comment**

**POST** `/`

Creates a new comment on an article.

**Authentication required**: `user_id` must be the ID of the authenticated user.

#### Request Content Type:

`application/json`

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Request Body Parameters:

The schema is validated in strict mode, so the value types must match exactly (no string-to-int coercion).

| Parameter    | Type     | Required | Description                          |
|--------------|----------|----------|--------------------------------------|
| `content`    | `string` | yes      | Comment text                         |
| `article_id` | `int`    | yes      | ID of the article being commented on |
| `user_id`    | `int`    | yes      | ID of the author (authenticated user)|

#### Example Request:

```http
POST /api/v1/comments/
Content-Type: application/json
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...

{
  "content": "Great article, thanks!",
  "article_id": 10,
  "user_id": 1
}
```

> ℹ️ `POST /api/v1/comments` (without the trailing slash) is redirected with `307 Temporary Redirect` to `/api/v1/comments/`.

#### Responses:

- **201 Created** — comment successfully created.
- **403 Forbidden** — `user_id` does not match the authenticated user.
- **422 Unprocessable Entity** — missing/invalid body fields.
- **500 Internal Server Error** — server/database error (e.g. unknown `article_id` or `user_id`).

#### Example Successful Response (201):

```json
{
  "id": 7,
  "content": "Great article, thanks!",
  "article_id": 10,
  "user_id": 1,
  "created_at": "2025-05-02T10:15:30.123456"
}
```

#### Example Error (403):

```json
{
  "detail": "No access."
}
```

### **Update Comment**

**PUT** `/{comment_id}`

Replaces the text of an existing comment.

**Authentication required**: only the comment author can update it.

#### URL Parameters:

| Parameter    | Type  | Required | Description |
|--------------|-------|----------|-------------|
| `comment_id` | `int` | yes      | Comment ID  |

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Request Body Parameters:

| Parameter | Type     | Required | Description      |
|-----------|----------|----------|------------------|
| `content` | `string` | yes      | New comment text |

#### Example Request:

```http
PUT /api/v1/comments/7
Content-Type: application/json
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...

{
  "content": "Updated comment text."
}
```

#### Responses:

- **200 OK** — comment successfully updated.
- **403 Forbidden** — the authenticated user is not the comment author.
- **422 Unprocessable Entity** — `comment_id` is not an integer or `content` is missing.
- **500 Internal Server Error** — server/database error.

> ⚠️ Ownership is verified before existence: if `comment_id` does not exist, the request fails with `500 Internal Server Error` rather than `404 Not Found`.

#### Example Successful Response (200):

```json
{
  "id": 7,
  "content": "Updated comment text.",
  "article_id": 10,
  "user_id": 1,
  "created_at": "2025-05-02T10:15:30.123456"
}
```

#### Example Error (403):

```json
{
  "detail": "No access."
}
```

### **Delete Comment**

**DELETE** `/{comment_id}`

Permanently deletes a comment.

**Authentication required**: only the comment author can delete it.

#### URL Parameters:

| Parameter    | Type  | Required | Description |
|--------------|-------|----------|-------------|
| `comment_id` | `int` | yes      | Comment ID  |

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Example Request:

```http
DELETE /api/v1/comments/7
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

#### Responses:

- **204 No Content** — comment successfully deleted (no response body).
- **403 Forbidden** — the authenticated user is not the comment author.
- **422 Unprocessable Entity** — `comment_id` is not an integer.
- **500 Internal Server Error** — server/database error.

> ⚠️ Ownership is verified before existence: if `comment_id` does not exist, the request fails with `500 Internal Server Error` rather than `404 Not Found`.

#### Example Error (403):

```json
{
  "detail": "No access."
}
```

### **List Comments by Article**

**GET** `/article/{article_id}`

Retrieve all comments belonging to a specific article.

#### URL Parameters:

| Parameter    | Type  | Required | Description |
|--------------|-------|----------|-------------|
| `article_id` | `int` | yes      | Article ID  |

#### Example Request:

```http
GET /api/v1/comments/article/10
```

#### Responses:

- **200 OK** — list of comments returned (empty array if the article has none).
- **422 Unprocessable Entity** — `article_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
[
  {
    "id": 7,
    "content": "Great article, thanks!",
    "article_id": 10,
    "user_id": 1,
    "created_at": "2025-05-02T10:15:30.123456"
  },
  {
    "id": 8,
    "content": "Very useful, bookmarking this.",
    "article_id": 10,
    "user_id": 2,
    "created_at": "2025-05-02T11:02:11.987654"
  }
]
```

### **List Comments by User**

**GET** `/user/{user_id}`

Retrieve all comments authored by a specific user.

#### URL Parameters:

| Parameter | Type  | Required | Description |
|-----------|-------|----------|-------------|
| `user_id` | `int` | yes      | User ID     |

#### Example Request:

```http
GET /api/v1/comments/user/1
```

#### Responses:

- **200 OK** — list of comments returned (empty array if the user has none).
- **422 Unprocessable Entity** — `user_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
[
  {
    "id": 7,
    "content": "Great article, thanks!",
    "article_id": 10,
    "user_id": 1,
    "created_at": "2025-05-02T10:15:30.123456"
  },
  {
    "id": 12,
    "content": "I disagree with the second point.",
    "article_id": 15,
    "user_id": 1,
    "created_at": "2025-05-03T09:41:00.000001"
  }
]
```

### Additional Notes

| Feature            | Description                                                                          |
|--------------------|--------------------------------------------------------------------------------------|
| **Ownership**      | `PUT`/`DELETE` compare the authenticated user with the comment's `user_id`.          |
| **Uniqueness**     | A comment can be created on any `article_id`; the ID itself is generated server-side. |
| **Deletion**       | Comments are hard-deleted, and their comment likes are removed via cascade.           |

---

## **Likes API**

Article likes and comment likes are served by two independent routers with the same behaviour and shape.

**Base URLs:**

| Resource      | Base URL                                    |
|---------------|---------------------------------------------|
| Article likes | `http://127.0.0.1:8000/api/v1/like_articles` |
| Comment likes | `http://127.0.0.1:8000/api/v1/like_comments` |

A like is identified by its composite key — `(article_id, user_id)` for article likes and `(comment_id, user_id)` for comment likes — so a user can like a given article or comment only once.

**Authentication:** `POST` and `DELETE` require a JWT (`Authorization: Bearer <token>`) and the `user_id` involved must match the authenticated user — otherwise `403 Forbidden`. `GET` endpoints are public.

> ℹ️ A missing `Authorization` header returns `403 Not authenticated`; an invalid or expired token returns `401 Unauthorized`.

### **Get Article Like**

**GET** `/api/v1/like_articles/{article_id}/{user_id}`

Retrieve the like left by a specific user on a specific article.

#### URL Parameters:

| Parameter    | Type  | Required | Description            |
|--------------|-------|----------|------------------------|
| `article_id` | `int` | yes      | ID of the liked article |
| `user_id`    | `int` | yes      | ID of the user who liked |

#### Example Request:

```http
GET /api/v1/like_articles/10/1
```

#### Responses:

- **200 OK** — like found and returned.
- **404 Not Found** — like not found.
- **422 Unprocessable Entity** — `article_id` or `user_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
{
  "article_id": 10,
  "user_id": 1,
  "created_at": "2025-05-02T10:20:00.654321"
}
```

#### Example Error (404):

```json
{
  "detail": "Like not found"
}
```

### **Create Article Like**

**POST** `/api/v1/like_articles/`

Likes an article on behalf of the authenticated user.

**Authentication required**: `user_id` must be the ID of the authenticated user.

#### Request Content Type:

`application/json`

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Request Body Parameters:

The schema is validated in strict mode, so the value types must match exactly.

| Parameter    | Type  | Required | Description                             |
|--------------|-------|----------|-----------------------------------------|
| `article_id` | `int` | yes      | ID of the article to like               |
| `user_id`    | `int` | yes      | ID of the author (authenticated user)   |

#### Example Request:

```http
POST /api/v1/like_articles/
Content-Type: application/json
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...

{
  "article_id": 10,
  "user_id": 1
}
```

> ℹ️ `POST /api/v1/like_articles` (without the trailing slash) is redirected with `307 Temporary Redirect` to `/api/v1/like_articles/`.

#### Responses:

- **201 Created** — like successfully created.
- **400 Bad Request** — the user has already liked this article.
- **403 Forbidden** — `user_id` does not match the authenticated user.
- **422 Unprocessable Entity** — missing/invalid body fields.
- **500 Internal Server Error** — server/database error (e.g. unknown `article_id` or `user_id`).

#### Example Successful Response (201):

```json
{
  "article_id": 10,
  "user_id": 1,
  "created_at": "2025-05-02T10:20:00.654321"
}
```

#### Example Error (400):

```json
{
  "detail": "Like already exists"
}
```

#### Example Error (403):

```json
{
  "detail": "No access."
}
```

### **Delete Article Like**

**DELETE** `/api/v1/like_articles/{article_id}/{user_id}`

Removes the like left by the authenticated user on an article (unlike).

**Authentication required**: only the like's own `user_id` can remove it.

#### URL Parameters:

| Parameter    | Type  | Required | Description            |
|--------------|-------|----------|------------------------|
| `article_id` | `int` | yes      | ID of the liked article |
| `user_id`    | `int` | yes      | ID of the user who liked |

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Example Request:

```http
DELETE /api/v1/like_articles/10/1
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

#### Responses:

- **204 No Content** — like successfully deleted (no response body).
- **403 Forbidden** — the authenticated user is not the like's owner.
- **404 Not Found** — like not found.
- **422 Unprocessable Entity** — `article_id` or `user_id` is not an integer.
- **500 Internal Server Error** — server/database error.

> ℹ️ Ownership is checked first, so a mismatching `user_id` returns `403` even when the like does not exist.

#### Example Error (403):

```json
{
  "detail": "No access."
}
```

#### Example Error (404):

```json
{
  "detail": "Like not found"
}
```

### **List Article Likes by Article**

**GET** `/api/v1/like_articles/article/{article_id}`

Retrieve all likes left on a specific article.

#### URL Parameters:

| Parameter    | Type  | Required | Description |
|--------------|-------|----------|-------------|
| `article_id` | `int` | yes      | Article ID  |

#### Example Request:

```http
GET /api/v1/like_articles/article/10
```

#### Responses:

- **200 OK** — list of likes returned (empty array if the article has none).
- **422 Unprocessable Entity** — `article_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
[
  {
    "article_id": 10,
    "user_id": 1,
    "created_at": "2025-05-02T10:20:00.654321"
  },
  {
    "article_id": 10,
    "user_id": 2,
    "created_at": "2025-05-02T12:05:44.111111"
  }
]
```

### **List Article Likes by User**

**GET** `/api/v1/like_articles/user/{user_id}`

Retrieve all articles liked by a specific user.

#### URL Parameters:

| Parameter | Type  | Required | Description |
|-----------|-------|----------|-------------|
| `user_id` | `int` | yes      | User ID     |

#### Example Request:

```http
GET /api/v1/like_articles/user/1
```

#### Responses:

- **200 OK** — list of likes returned (empty array if the user has none).
- **422 Unprocessable Entity** — `user_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
[
  {
    "article_id": 10,
    "user_id": 1,
    "created_at": "2025-05-02T10:20:00.654321"
  },
  {
    "article_id": 15,
    "user_id": 1,
    "created_at": "2025-05-03T08:00:00.000001"
  }
]
```

### **Get Comment Like**

**GET** `/api/v1/like_comments/{comment_id}/{user_id}`

Retrieve the like left by a specific user on a specific comment.

#### URL Parameters:

| Parameter    | Type  | Required | Description             |
|--------------|-------|----------|-------------------------|
| `comment_id` | `int` | yes      | ID of the liked comment |
| `user_id`    | `int` | yes      | ID of the user who liked|

#### Example Request:

```http
GET /api/v1/like_comments/7/1
```

#### Responses:

- **200 OK** — like found and returned.
- **404 Not Found** — like not found.
- **422 Unprocessable Entity** — `comment_id` or `user_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
{
  "comment_id": 7,
  "user_id": 1,
  "created_at": "2025-05-02T10:25:10.222222"
}
```

#### Example Error (404):

```json
{
  "detail": "Like not found"
}
```

### **Create Comment Like**

**POST** `/api/v1/like_comments/`

Likes a comment on behalf of the authenticated user.

**Authentication required**: `user_id` must be the ID of the authenticated user.

#### Request Content Type:

`application/json`

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Request Body Parameters:

The schema is validated in strict mode, so the value types must match exactly.

| Parameter    | Type  | Required | Description                           |
|--------------|-------|----------|---------------------------------------|
| `comment_id` | `int` | yes      | ID of the comment to like             |
| `user_id`    | `int` | yes      | ID of the author (authenticated user) |

#### Example Request:

```http
POST /api/v1/like_comments/
Content-Type: application/json
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...

{
  "comment_id": 7,
  "user_id": 1
}
```

> ℹ️ `POST /api/v1/like_comments` (without the trailing slash) is redirected with `307 Temporary Redirect` to `/api/v1/like_comments/`.

#### Responses:

- **201 Created** — like successfully created.
- **400 Bad Request** — the user has already liked this comment.
- **403 Forbidden** — `user_id` does not match the authenticated user.
- **422 Unprocessable Entity** — missing/invalid body fields.
- **500 Internal Server Error** — server/database error (e.g. unknown `comment_id` or `user_id`).

#### Example Successful Response (201):

```json
{
  "comment_id": 7,
  "user_id": 1
}
```

> ℹ️ The create response uses the base schema, so it contains only `comment_id` and `user_id` — no `created_at`.

#### Example Error (400):

```json
{
  "detail": "Like already exists"
}
```

#### Example Error (403):

```json
{
  "detail": "No access."
}
```

### **Delete Comment Like**

**DELETE** `/api/v1/like_comments/{comment_id}/{user_id}`

Removes the like left by the authenticated user on a comment.

**Authentication required**: only the like's own `user_id` can remove it.

#### URL Parameters:

| Parameter    | Type  | Required | Description             |
|--------------|-------|----------|-------------------------|
| `comment_id` | `int` | yes      | ID of the liked comment |
| `user_id`    | `int` | yes      | ID of the user who liked|

#### Headers:

| Header          | Value            | Required | Description                  |
|-----------------|------------------|----------|------------------------------|
| `Authorization` | `Bearer {token}` | yes      | JWT token for authentication |

#### Example Request:

```http
DELETE /api/v1/like_comments/7/1
Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...
```

#### Responses:

- **204 No Content** — like successfully deleted (no response body).
- **403 Forbidden** — the authenticated user is not the like's owner.
- **404 Not Found** — like not found.
- **422 Unprocessable Entity** — `comment_id` or `user_id` is not an integer.
- **500 Internal Server Error** — server/database error.

> ℹ️ Existence is checked first here, so a missing like returns `404` and ownership is only evaluated for existing likes.

#### Example Error (404):

```json
{
  "detail": "Like not found"
}
```

#### Example Error (403):

```json
{
  "detail": "No access."
}
```

### **List Comment Likes by Comment**

**GET** `/api/v1/like_comments/comment/{comment_id}`

Retrieve all likes left on a specific comment.

#### URL Parameters:

| Parameter    | Type  | Required | Description |
|--------------|-------|----------|-------------|
| `comment_id` | `int` | yes      | Comment ID  |

#### Example Request:

```http
GET /api/v1/like_comments/comment/7
```

#### Responses:

- **200 OK** — list of likes returned (empty array if the comment has none).
- **422 Unprocessable Entity** — `comment_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
[
  {
    "comment_id": 7,
    "user_id": 1,
    "created_at": "2025-05-02T10:25:10.222222"
  },
  {
    "comment_id": 7,
    "user_id": 3,
    "created_at": "2025-05-02T13:12:05.333333"
  }
]
```

### **List Comment Likes by User**

**GET** `/api/v1/like_comments/user/{user_id}`

Retrieve all comments liked by a specific user.

#### URL Parameters:

| Parameter | Type  | Required | Description |
|-----------|-------|----------|-------------|
| `user_id` | `int` | yes      | User ID     |

#### Example Request:

```http
GET /api/v1/like_comments/user/1
```

#### Responses:

- **200 OK** — list of likes returned (empty array if the user has none).
- **422 Unprocessable Entity** — `user_id` is not an integer.
- **500 Internal Server Error** — server/database error.

#### Example Successful Response (200):

```json
[
  {
    "comment_id": 7,
    "user_id": 1,
    "created_at": "2025-05-02T10:25:10.222222"
  },
  {
    "comment_id": 9,
    "user_id": 1,
    "created_at": "2025-05-04T07:30:00.000001"
  }
]
```

### Additional Notes

| Feature            | Description                                                                                     |
|--------------------|-------------------------------------------------------------------------------------------------|
| **Uniqueness**     | Composite primary keys `(article_id, user_id)` / `(comment_id, user_id)` allow one like per pair. |
| **Idempotency**    | Repeating `DELETE` on a missing like returns `404`, not `204`.                                   |
| **Timestamps**     | `created_at` is stored/returned without timezone information.                                    |
| **Auth bypass**    | When `disable_auth` is enabled in settings, `get_current_auth_user` is overridden with a dummy user. |
