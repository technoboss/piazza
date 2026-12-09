# Shared descriptions of the error responses, so /docs lists the
# possible 4xx answers of every endpoint in the same words. 
# Merge what an endpoint needs into its decorator: responses={**UNAUTHORIZED, **NOT_FOUND}.

from app.schemas import ErrorOut

UNAUTHORIZED = {401: {"model": ErrorOut, "description": "Missing, invalid or expired token."}}
BAD_LOGIN = {401: {"model": ErrorOut, "description": "Incorrect email or password."}}
FORBIDDEN = {403: {"model": ErrorOut, "description": "Authors cannot react to their own post."}}
NOT_FOUND = {404: {"model": ErrorOut, "description": "The post does not exist."}}
CONFLICT_EXPIRED = {409: {"model": ErrorOut, "description": "The post has expired: no further reactions or comments."}}
CONFLICT_DUPLICATE = {409: {"model": ErrorOut, "description": "Email or username already registered."}}