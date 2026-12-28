from uuid import UUID

from fastapi import APIRouter, Request, Response

from buddi import catalog
from buddi.catalog import CustomerData, CustomerInUse
from buddi.core.brazil import money
from buddi.web.deps import Db, Form, Me, Now
from buddi.web.forms import Invalid, ServiceForm, read
from buddi.web.pages import panel, redirect

router = APIRouter()


@router.get("/servicos")
def services(request: Request, db: Db, me: Me, now: Now) -> Response:
    return panel(request, db, me, now, "services.html", services=catalog.list_services(db, me.id))


@router.get("/servicos/novo")
def new_service(request: Request, db: Db, me: Me, now: Now) -> Response:
    return panel(request, db, me, now, "service.html", form={}, problems={}, id=None)


@router.post("/servicos/novo")
def add_service(request: Request, db: Db, me: Me, now: Now, form: Form) -> Response:
    try:
        catalog.add_service(db, me.id, read(ServiceForm, form))
    except Invalid as invalid:
        context = {"form": form, "problems": invalid.problems, "id": None}
        return panel(request, db, me, now, "service.html", status=422, **context)
    return redirect("/servicos?aviso=salvo")


@router.get("/servicos/{service_id}")
def service(request: Request, db: Db, me: Me, now: Now, service_id: UUID) -> Response:
    found = catalog.read_service(db, me.id, service_id)
    form = {
        "name": found.name,
        "description": found.description,
        "unit": found.unit,
        "unit_price": money(found.unit_price),
    }
    return panel(request, db, me, now, "service.html", form=form, problems={}, id=service_id)


@router.post("/servicos/{service_id}")
def change_service(request: Request, db: Db, me: Me, now: Now, service_id: UUID, form: Form) -> Response:
    try:
        catalog.change_service(db, me.id, service_id, read(ServiceForm, form))
    except Invalid as invalid:
        context = {"form": form, "problems": invalid.problems, "id": service_id}
        return panel(request, db, me, now, "service.html", status=422, **context)
    return redirect("/servicos?aviso=salvo")


@router.post("/servicos/{service_id}/apagar")
def remove_service(db: Db, me: Me, service_id: UUID) -> Response:
    catalog.remove_service(db, me.id, service_id)
    return redirect("/servicos?aviso=apagado")


@router.get("/clientes")
def customers(request: Request, db: Db, me: Me, now: Now) -> Response:
    return panel(request, db, me, now, "customers.html", customers=catalog.list_customers(db, me.id))


@router.get("/clientes/novo")
def new_customer(request: Request, db: Db, me: Me, now: Now) -> Response:
    return panel(request, db, me, now, "customer_form.html", form={}, problems={}, id=None)


@router.post("/clientes/novo")
def add_customer(request: Request, db: Db, me: Me, now: Now, form: Form) -> Response:
    try:
        catalog.add_customer(db, me.id, read(CustomerData, form))
    except Invalid as invalid:
        context = {"form": form, "problems": invalid.problems, "id": None}
        return panel(request, db, me, now, "customer_form.html", status=422, **context)
    return redirect("/clientes?aviso=salvo")


@router.get("/clientes/{customer_id}")
def customer(request: Request, db: Db, me: Me, now: Now, customer_id: UUID) -> Response:
    found = catalog.read_customer(db, me.id, customer_id)
    form = {"name": found.name, "phone": found.phone, "email": found.email, "address": found.address}
    return panel(request, db, me, now, "customer_form.html", form=form, problems={}, id=customer_id)


@router.post("/clientes/{customer_id}")
def change_customer(request: Request, db: Db, me: Me, now: Now, customer_id: UUID, form: Form) -> Response:
    try:
        catalog.change_customer(db, me.id, customer_id, read(CustomerData, form))
    except Invalid as invalid:
        context = {"form": form, "problems": invalid.problems, "id": customer_id}
        return panel(request, db, me, now, "customer_form.html", status=422, **context)
    return redirect("/clientes?aviso=salvo")


@router.post("/clientes/{customer_id}/apagar")
def remove_customer(request: Request, db: Db, me: Me, now: Now, customer_id: UUID) -> Response:
    try:
        catalog.remove_customer(db, me.id, customer_id)
    except CustomerInUse:
        found = catalog.read_customer(db, me.id, customer_id)
        form = {"name": found.name, "phone": found.phone, "email": found.email, "address": found.address}
        context = {"form": form, "problems": {}, "id": customer_id, "in_use": True}
        return panel(request, db, me, now, "customer_form.html", status=409, **context)
    return redirect("/clientes?aviso=apagado")
