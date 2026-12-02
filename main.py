from fastapi import FastAPI, HTTPException, Header, Query, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, Float
from sqlalchemy.orm import sessionmaker, declarative_base
import jwt, bcrypt, json, time

engine = create_engine("sqlite:///taxi.db", connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine)
Base = declarative_base()

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String, unique=True)
    password = Column(String)
    role = Column(String)

class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    from_addr = Column(String)
    to_addr = Column(String)
    price = Column(Float)
    status = Column(String, default="new")
    passenger_id = Column(Integer)
    driver_id = Column(Integer, nullable=True)

class Offer(Base):
    __tablename__ = "offers"
    id = Column(Integer, primary_key=True)
    order_id = Column(Integer)
    driver_id = Column(Integer)
    price = Column(Float)
    arrival_time = Column(String)

Base.metadata.create_all(bind=engine)
app = FastAPI()
SECRET = "secret"

class Reg(BaseModel):
    username: str
    password: str
    role: str

class Log(BaseModel):
    username: str
    password: str

class OrderIn(BaseModel):
    from_addr: str
    to_addr: str
    price: float

class OfferIn(BaseModel):
    price: float
    arrival_time: str

def get_db():
    db = Session()
    try:
        yield db
    finally:
        db.close()

def get_user(authorization: str = Header(None), db=Depends(get_db)):
    if not authorization:
        raise HTTPException(401)
    try:
        data = jwt.decode(authorization.replace("Bearer ", ""), SECRET, algorithms=["HS256"])
    except:
        raise HTTPException(401)
    u = db.query(User).filter(User.username == data["username"]).first()
    if not u:
        raise HTTPException(401)
    return u

@app.post("/register")
def register(d: Reg, db=Depends(get_db)):
    if db.query(User).filter(User.username == d.username).first():
        raise HTTPException(400)
    h = bcrypt.hashpw(d.password.encode(), bcrypt.gensalt()).decode()
    db.add(User(username=d.username, password=h, role=d.role))
    db.commit()
    return {"ok": True}

@app.post("/login")
def login(d: Log, db=Depends(get_db)):
    u = db.query(User).filter(User.username == d.username).first()
    if not u or not bcrypt.checkpw(d.password.encode(), u.password.encode()):
        raise HTTPException(401)
    t = jwt.encode({"username": u.username, "role": u.role, "user_id": u.id}, SECRET, algorithm="HS256")
    return {"access_token": t}

@app.post("/orders")
def create_order(d: OrderIn, u=Depends(get_user), db=Depends(get_db)):
    if u.role != "passenger":
        raise HTTPException(403)
    o = Order(from_addr=d.from_addr, to_addr=d.to_addr, price=d.price, passenger_id=u.id)
    db.add(o)
    db.commit()
    db.refresh(o)
    return {"id": o.id, "status": o.status}

@app.post("/orders/{oid}/offers")
def add_offer(oid: int, d: OfferIn, u=Depends(get_user), db=Depends(get_db)):
    if u.role != "driver":
        raise HTTPException(403)
    o = db.query(Order).filter(Order.id == oid).first()
    if not o or o.status != "new":
        raise HTTPException(400)
    if db.query(Offer).filter(Offer.order_id == oid, Offer.driver_id == u.id).first():
        raise HTTPException(400)
    db.add(Offer(order_id=oid, driver_id=u.id, price=d.price, arrival_time=d.arrival_time))
    db.commit()
    return {"ok": True}

@app.post("/orders/{oid}/choose")
def choose(oid: int, body: dict, u=Depends(get_user), db=Depends(get_db)):
    if u.role != "passenger":
        raise HTTPException(403)
    o = db.query(Order).filter(Order.id == oid, Order.passenger_id == u.id).first()
    if not o:
        raise HTTPException(403)
    of = db.query(Offer).filter(Offer.id == body["offer_id"], Offer.order_id == oid).first()
    if not of:
        raise HTTPException(404)
    o.driver_id = of.driver_id
    o.status = "taken"
    db.commit()
    return {"ok": True}

@app.post("/orders/{oid}/cancel")
def cancel(oid: int, u=Depends(get_user), db=Depends(get_db)):
    if u.role != "passenger":
        raise HTTPException(403)
    o = db.query(Order).filter(Order.id == oid, Order.passenger_id == u.id).first()
    if not o:
        raise HTTPException(403)
    o.status = "cancelled"
    db.commit()
    return {"ok": True}

@app.post("/orders/{oid}/complete")
def complete(oid: int, u=Depends(get_user), db=Depends(get_db)):
    if u.role != "driver":
        raise HTTPException(403)
    o = db.query(Order).filter(Order.id == oid, Order.driver_id == u.id).first()
    if not o:
        raise HTTPException(403)
    o.status = "completed"
    db.commit()
    return {"ok": True}

@app.get("/orders/my")
def my_orders(u=Depends(get_user), db=Depends(get_db)):
    if u.role == "passenger":
        orders = db.query(Order).filter(Order.passenger_id == u.id).all()
    else:
        orders = db.query(Order).filter(Order.driver_id == u.id).all()
    res = []
    for o in orders:
        offers = db.query(Offer).filter(Offer.order_id == o.id).all()
        res.append({"id": o.id, "from": o.from_addr, "to": o.to_addr, "price": o.price, "status": o.status,
                    "offers": [{"id": f.id, "price": f.price, "arrival_time": f.arrival_time} for f in offers]})
    return res

@app.get("/orders/new")
def new_orders(u=Depends(get_user), db=Depends(get_db)):
    if u.role != "driver":
        raise HTTPException(403)
    return [{"id": o.id, "from": o.from_addr, "to": o.to_addr, "price": o.price}
            for o in db.query(Order).filter(Order.status == "new").all()]

@app.get("/sse")
def sse(token: str = Query(...)):
    try:
        data = jwt.decode(token, SECRET, algorithms=["HS256"])
    except:
        raise HTTPException(401)
    def gen():
        last = ""
        while True:
            db = Session()
            if data["role"] == "driver":
                orders = db.query(Order).filter(Order.status.in_(["new", "taken"])).all()
            else:
                orders = db.query(Order).filter(Order.passenger_id == data["user_id"]).all()
            cur = json.dumps([{"id": o.id, "status": o.status, "driver_id": o.driver_id} for o in orders])
            if cur != last:
                yield f"data: {cur}\n\n"
                last = cur
            db.close()
            time.sleep(1)
    return StreamingResponse(gen(), media_type="text/event-stream")