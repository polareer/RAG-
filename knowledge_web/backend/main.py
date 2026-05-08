from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import uvicorn
import sys
import os
import mysql.connector
from mysql.connector import cursor
from mysql.connector import Error

def get_db_connection():
    connection = mysql.connector.connect(
        host='localhost',
        port=3306,
        user="root",
        password="200281",
        database="info-vehicle"
    )
    return connection

def get_db():
    connection = get_db_connection()
    db = connection.cursor()

    try:
        yield db
    finally:
        db.close()
        connection.close()

# 添加上级目录到系统路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core.search_engine import SearchEngine

app = FastAPI(title="智能问答系统API")

# 配置CORS
app.add_middleware(
    CORSMiddleware,
    # 为了让局域网内通过机器IP访问的前端可以请求后端，开发阶段临时允许所有来源。
    # 生产环境请替换为具体的前端域名或IP，例如 ["http://192.168.61.125:5500"]
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],  # 明确指定允许的方法
    allow_headers=["*"],
    expose_headers=["*"]  # 允许前端访问响应头
)

# 初始化搜索引擎
search_engine = SearchEngine()

class SearchRequest(BaseModel):
    question: str
    top_k_final: int = 5
    min_score: float = 0.3
    fusion_method: str = "rerank"
    use_semantic_optimization: bool = True  
    vin: Optional[str] = None
    vehicle_number: Optional[str] = None
    engine_model: Optional[str] = None
    vehicle_series: Optional[str] = None
    filter_label: Optional[str] = None

class SearchResponse(BaseModel):
    results: List[dict]
    query_time: float
    generated_answer: Optional[str] = None
    vin: Optional[str] = None
    vehicle_number: Optional[str] = None
    engine_model: Optional[str] = None
    vehicle_series: Optional[str] = None 
    filter_label: Optional[str] = None 
    vehicle_info: Optional[dict] = None
    query_by: Optional[str] = None
    matched_vehicle: Optional[str] = None
    search_params: Optional[dict] = None

    class Config:
        schema_extra = {
            "example": {
                "results": [
                    {
                        "content": "智尊版L车型配备了最新的智能驾驶系统...",
                        "score": 0.95,
                        "source": "产品手册"
                    }
                ],
                "query_time": 1.23,
                "generated_answer": "智尊版L车型的主要特点包括：1. 最新的智能驾驶系统...",
                "vin": "LSVAM4187C2184841",
                "vehicle_number": "京A12345",
                "engine_model": "EA888",
                "vehicle_series": "帕萨特"
            }
        }

@app.post("/api/search", response_model=SearchResponse)
async def search(request: SearchRequest):
    try:
        print(f"🔍 接收到搜索请求: question='{request.question}', filter_label='{request.filter_label}'")
        
        # 处理车辆信息和发动机型号、车系
        engine_model = request.engine_model
        vehicle_series = request.vehicle_series
        vehicle_info = None
        query_by = None
        matched_vehicle = None
        
        # 如果有车辆识别信息，查询车辆信息
        if request.vin or request.vehicle_number:
            if request.vin:
                vehicle_info = query_vehicle_by_vin(request.vin)
                if vehicle_info:
                    query_by = "vin"
                    matched_vehicle = request.vin
            elif request.vehicle_number:
                vehicle_info = query_vehicle_by_vehicle_number(request.vehicle_number)
                if vehicle_info:
                    query_by = "vehicle_number"
                    matched_vehicle = request.vehicle_number
            
            # 如果提供了车辆信息但没有指定engine_model，从查询结果中获取
            if vehicle_info:
                # 只有当前端没有提供时才使用数据库中的值
                if not engine_model:
                    engine_model = vehicle_info.get('engine_model')
                if not vehicle_series:
                    vehicle_series = vehicle_info.get('vehicle_series')
        
        # 调用搜索引擎
        results, query_time, generated_answer = search_engine.search(
            question=request.question,
            top_k_final=request.top_k_final,
            min_score=request.min_score,
            use_semantic=request.use_semantic_optimization,
            fusion_method=request.fusion_method,
            engine_model=engine_model,
            vehicle_series=vehicle_series,
            filter_label=request.filter_label
        )
        
        # 构建返回数据 - 确保所有情况都有相同的结构
        response_data = {
            "results": results,
            "query_time": query_time,
            "generated_answer": generated_answer,
            "vin": request.vin,
            "vehicle_number": request.vehicle_number,
            "engine_model": engine_model,
            "vehicle_series": vehicle_series,
            "filter_label": request.filter_label,
            "search_params": {
                "question": request.question,
                "top_k_final": request.top_k_final,
                "min_score": request.min_score,
                "use_semantic_optimization": request.use_semantic_optimization
            }
        }
        
        # 如果有车辆信息，添加到响应中
        if vehicle_info:
            response_data["vehicle_info"] = vehicle_info
            response_data["query_by"] = query_by
            response_data["matched_vehicle"] = matched_vehicle
            response_data["results"] = results
            response_data["query_time"] = query_time
            response_data["vin"] = request.vin
            
        print(f"返回数据中的字段: {list(response_data.keys())}")  # 调试信息
        if 'vehicle_info' in response_data:
            print(f"车辆信息: {response_data['vehicle_info']}")
        
        return SearchResponse(**response_data)
        
    except Exception as e:
        import traceback
        error_detail = f"搜索过程中发生错误: {str(e)}\n{traceback.format_exc()}"
        print(error_detail)
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/info_vehicle")
async def get_vehicles(db: cursor.MySQLCursor = Depends(get_db)):
    try:
        query = "SELECT * FROM vehicle_param_info LIMIT 10"
        db.execute(query)
        result = db.fetchall()
        if result:
            return {"vehicles": result}
        else:
            return {"message": "No vehicles found"}
    except Error as e:
        raise HTTPException(status_code=500, detail=f"数据库查询失败: {str(e)}")

# 假设您有一个车辆信息数据库表或集合
def query_vehicle_by_vin(vin: str):
    """
    根据VIN码查询车辆信息 (同步版本)
    """
    try:
        # 创建数据库连接
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)  # 返回字典格式的结果
        
        query = """
        SELECT 
            vin, 
            vehicle_number, 
            terminal_id, 
            vehicle_factory, 
            vehicle_series, 
            vehicle_type, 
            vehicle_fuel_type, 
            engine_factory, 
            engine_model
        FROM vehicle_param_info
        WHERE vin = %s
        """
        
        # 执行查询
        cursor.execute(query, (vin,))
        result = cursor.fetchone()  # 获取单条记录
        
        cursor.close()
        connection.close()
        
        return result  # 直接返回字典
        
    except Exception as e:
        print(f"查询VIN错误: {e}")
        return None

def query_vehicle_by_vehicle_number(vehicle_number: str):
    """
    根据车牌号查询车辆信息 (同步版本)
    """
    try:
        # 创建数据库连接
        connection = get_db_connection()
        cursor = connection.cursor(dictionary=True)  # 返回字典格式的结果
        
        query = """
        SELECT 
            vin, 
            vehicle_number, 
            terminal_id, 
            vehicle_factory, 
            vehicle_series, 
            vehicle_type, 
            vehicle_fuel_type, 
            engine_factory, 
            engine_model
        FROM vehicle_param_info
        WHERE vehicle_number = %s
        """
        
        # 执行查询
        cursor.execute(query, (vehicle_number,))
        result = cursor.fetchone()  # 获取单条记录
        
        cursor.close()
        connection.close()
        
        return result  # 直接返回字典
        
    except Exception as e:
        print(f"查询车牌号错误: {e}")
        return None

@app.get("/get-vehicle-info")
async def get_vehicle_info(vin: str = None, vehicle_number: str = None):
    """
    获取完整的车辆信息
    优先级：vin > vehicle_number
    """
    if not vin and not vehicle_number:
        raise HTTPException(status_code=400, detail="请输入VIN码或车牌号")
    
    query_by = None
    vehicle_info = None
    
    # 优先按VIN查询
    if vin:
        vehicle_info = query_vehicle_by_vin(vin)  # 直接调用同步函数
        if vehicle_info:
            query_by = "vin"
            return {
                "vehicle_info": vehicle_info,
                "query_by": query_by,
                "matched_vehicle": vin
            }
    
    # 如果VIN没找到或没提供，按车牌号查询
    if vehicle_number:
        vehicle_info = query_vehicle_by_vehicle_number(vehicle_number)
        if vehicle_info:
            query_by = "vehicle_number"
            return {
                "vehicle_info": vehicle_info,
                "query_by": query_by,
                "matched_vehicle": vehicle_number
            }
    
    # 如果都没有找到
    raise HTTPException(status_code=404, detail="数据库中没有该车辆")

@app.get("/get-engine-model")
async def get_engine_model(
    vin: Optional[str] = Query(None, description="VIN码"),
    vehicle_number: Optional[str] = Query(None, description="车牌号")
):
    # 参数验证
    if not vin and not vehicle_number:
        raise HTTPException(status_code=400, detail="必须提供VIN码或车牌号")
    
    connection = get_db_connection()
    if not connection:
        raise HTTPException(status_code=500, detail="数据库连接失败")
    
    try:
        cursor = connection.cursor(dictionary=True)
        
        if vin and vehicle_number:
            # 同时提供VIN和车牌号，优先使用VIN
            query = "SELECT engine_model FROM vehicle_param_info WHERE vin = %s OR vehicle_number = %s"
            cursor.execute(query, (vin, vehicle_number))
        elif vin:
            # 只提供VIN
            query = "SELECT engine_model FROM vehicle_param_info WHERE vin = %s"
            cursor.execute(query, (vin,))
        else:
            # 只提供车牌号
            query = "SELECT engine_model FROM vehicle_param_info WHERE vehicle_number = %s"
            cursor.execute(query, (vehicle_number,))
        
        result = cursor.fetchone()
        
        if result:
            return {
                "success": True,
                "engine_model": result['engine_model'],
                "query_by": "vin" if vin else "vehicle_number"
            }
        else:
            raise HTTPException(status_code=404, detail="未找到对应的车辆信息")         
    except Error as e:
        raise HTTPException(status_code=500, detail=f"数据库查询错误: {e}")

@app.get("/health")
async def health_check(db = Depends(get_db)):
    """健康检查端点"""
    try:
        db.execute("SELECT 1")
        return {"status": "healthy", "database": "connected"}
    except Error as e:
        raise HTTPException(status_code=500, detail=f"数据库连接失败: {str(e)}")

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)